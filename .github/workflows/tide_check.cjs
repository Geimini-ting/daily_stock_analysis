// Minimal DOM contract for the standalone dashboard; no broker or network calls.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const folder=process.argv[2]||'docs';
const read=name=>fs.readFileSync(folder+'/'+name,'utf8');
const body=read('index.html'), data=read('tide-live.json'), db=JSON.parse(data);
assert.equal(body,read('next.html'));
const embedded=body.split('type="application/json">')[1].split('</script>')[0];
assert.deepEqual(JSON.parse(embedded),db);
const nodes={data:{textContent:embedded},stamp:{},nav:{},content:{}};
const win={location:{hash:'#overview'},scrollTo(){}};
let listener;
const doc={getElementById:id=>nodes[id],addEventListener:(evt,f)=>listener=f};
vm.runInNewContext(body.split('<script>').at(-1).split('</script>')[0],{document:doc,window:win},{timeout:3000});
const click=dataset=>listener({target:{closest:()=>({dataset})}});
const current=()=>nodes.content.innerHTML;
for(const m of ['A','HK','US']){
 click({market:m});
 assert.equal((current().match(/class="security"/g)||[]).length,10);
 for(const r of db.stocks.filter(s=>s.m===m))assert.ok(current().includes(r.code));
 for(let i=0;i<3;i++)click({sort:String(i)});
}
for(const i of [1,2,3,4,0]){
 click({go:String(i)});
 assert.ok(!/NaN|undefined|Infinity|研究档案/.test(current()));
 if(i>0&&i<4){
  const s=db.score;
  assert.ok(current().includes(s.verified?(100*s.correct/s.verified).toFixed(1)+'%':'待核验'));
 }
 if(i===4)assert.ok(current().includes(db.portfolio.net.toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2})));
}
// Check a partial next release in an isolated rendering. Production data stays untouched.
const preview = JSON.parse(embedded);
preview.cutoff = "2099-01-05T17:00:00+08:00";
preview.issued.A = "2099-01-05";
preview.research.eligible.A = true;
preview.status.US = "待发布";
preview.status.HK = "休市";
preview.portfolio.settledThrough = "2099-01-04";
preview.asiaEstimate = {date:"2099-01-04", a:1, hk:1};
nodes.data.textContent=JSON.stringify(preview);
vm.runInNewContext(body.split('<script>').at(-1).split('</script>')[0],{document:doc,window:win},{timeout:3000});
click({go:"2"});
assert.ok(current().includes("30 项</span>"));
assert.ok(current().includes("休市") && current().includes("待发布"));
assert.ok(!current().includes("亚洲市场暂估"));
console.log('Dashboard verified: 30 stocks, 90 targets, 5 tabs, grades, CNY balance and both entry points.');
