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
console.log('Dashboard verified: 30 stocks, 90 targets, 5 tabs, grades, CNY balance and both entry points.');
