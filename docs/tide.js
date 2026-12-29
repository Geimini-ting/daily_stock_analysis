'use strict';

const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];
const repo = 'https://github.com/Geimini-ting/daily_stock_analysis';
const raw = 'https://raw.githubusercontent.com/Geimini-ting/daily_stock_analysis/main/docs/';
const seed = '2026-12-29', markets = ['A','HK','US'], terms = [1,3,15];
const names = {A:'A 股',HK:'港股',US:'美股'}, units={A:'人民币',HK:'港元',US:'美元'}, cash={A:'¥',HK:'HK$',US:'$'};
const locations={A:'shanghai',HK:'hongkong',US:'newyork'};
const statuses={late:'逾期待核验',missing:'缺少收盘价',conflict:'行情源冲突',adjustment:'价格待复核',pending:'待到期'};
const titles={overview:'三地科技股预测',results:'到期复盘',daily:'每日进度',archive:'研究档案',history:'历史准确率'};
const icons={
  aim:'<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
  tick:'<path d="m5 12 4.5 4.5L19 7"/>',
  done:'<path d="M21 11a9 9 0 1 1-6-8M8 11l4 4 9-10"/>',
  reports:'<rect x="4" y="3" width="16" height="18" rx="3"/><path d="M8 16v-4m4 4V8m4 8v-6"/>',
  search:'<circle cx="10.5" cy="10.5" r="6.8"/><path d="m16 16 5 5"/>',
  download:'<path d="M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5"/>',
  calendar:'<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 10h18"/>',
  down:'<path d="m6 9 6 6 6-6"/>', next:'<path d="m9 6 6 6-6 6"/>',
  close:'<path d="m6 6 12 12M6 18 18 6"/>', prev:'<path d="m15 6-6 6 6 6"/>',
  sort:'<path fill="currentColor" stroke="none" d="M12 4 6 10h12zM12 20l-6-6h12z"/>',
  arrow:'<path d="M4 12h16m-6-6 6 6-6 6"/>',
  external:'<path d="M6 18 18 6M7 6h11v11"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  star:'<path d="m12 2.5 2.9 6 6.6 1-4.8 4.7 1.2 6.6-5.9-3.1-5.9 3.1 1.2-6.6-4.8-4.7 6.6-1z"/>',
  refresh:'<path d="M21 10a9 9 0 1 0-1.6 7M21 4v6h-6"/>',
  moon:'<path d="M21 13A9 9 0 1 1 11 3 7.6 7.6 0 0 0 21 13Z"/>',
  sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19m0-14-1.5 1.5m-11 11L5 19"/>',
  filter:'<path d="M4 6h16M7 12h10M10 18h4"/>',
  github:'<path fill="currentColor" stroke="none" d="M12 .9a11.4 11.4 0 0 0-3.6 22.2c.6.1.8-.2.8-.5v-2.1c-3.2.7-3.9-1.3-3.9-1.3-.5-1.3-1.3-1.7-1.3-1.7-1.1-.8.1-.8.1-.8 1.1.1 1.7 1.2 1.7 1.2 1 1.8 2.7 1.3 3.4 1 .1-.8.4-1.3.7-1.6-2.6-.3-5.3-1.3-5.3-5.7 0-1.2.4-2.3 1.2-3.1-.1-.3-.5-1.6.1-3.1 0 0 1-.3 3.2 1.2a11 11 0 0 1 5.8 0C17 5.1 18 5.4 18 5.4c.6 1.5.2 2.8.1 3.1.8.8 1.2 1.9 1.2 3.1 0 4.4-2.7 5.4-5.3 5.7.4.4.8 1.1.8 2.2v3.1c0 .3.2.6.8.5A11.4 11.4 0 0 0 12 .9Z"/>'
};
function icon(name,size=17){return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" fill="none">${icons[name]}</svg>`}
function wave(){
  const path=Array.from({length:51},(_,i)=>{
    const k=i/50;
    return `<path opacity="${.2+.56*k}" d="M-8 ${99+k*110} C183 ${95+k*150} 189 ${14+k*255} 386 ${96+k*34} S644 ${168-k*198} 803 ${63+k*73} S1014 ${-40+k*195} 1130 ${44+k*17}"/>`
  }).join('');
  $('#wave').innerHTML=`<svg viewBox="0 0 1100 248" width="100%" height="100%" preserveAspectRatio="none"><defs>
  <linearGradient id="sea"><stop stop-color="#358aba" stop-opacity="0"/><stop offset=".28" stop-color="#2b97d4" stop-opacity=".53"/><stop offset=".62" stop-color="#31eacf"/><stop offset="1" stop-color="#2391cd" stop-opacity=".58"/></linearGradient>
  </defs><g stroke="url(#sea)" stroke-width=".78" fill="none">${path}</g></svg>`;
}
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const external=(href,t)=>/^https:\/\//.test(href)?`<a target="_blank" rel="noopener noreferrer" href="${esc(href)}">${esc(t)} ${icon('external',14)}</a>`:'';
const opt=(key,label,cur)=>`<option value="${esc(key)}" ${key==cur?'selected':''}>${esc(label)}</option>`;
const fmt=x=>Number(x).toFixed(Math.round(x*1000)%10?3:2);
const pct=(v,b)=>100*(v-b)/b;
const plus=n=>(n>0?'+':'')+n.toFixed(2)+'%';
const percent=(n,total)=>total?(100*n/total).toFixed(1)+'%':'—';
const color=v=>v>0?'up':v<0?'down':'flat';
const dir=(x,b)=>x>b?'涨':x<b?'跌':'平';
const isDone=r=>r.status==='verified'&&Number.isFinite(r.actual);
const key=(m,c)=>m+'-'+c;
const isSeed=d=>d===seed;
const official=(d)=>isSeed(d)?'snapshot':'regular';
const status=r=>isDone(r)?(r.hit?'命中':'未命中'):(statuses[r.status]||'待核验');
const flag=(m)=>!markets.includes(m)?'':`<span class="flag ${m}">${names[m]}</span>`;
const rateCell=(n)=>`<span class="${color(n)}">${plus(n)}</span>`;
function basis(m,d,asof,cutoff){
  if(isSeed(d))return m==='US'?'2026-12-28 常规收盘，12 月 30 日起计期':`2026-12-29 ${cutoff||'11:19'} 盘中价`;
  return asof+' 常规收盘';
}
function persist(key,value){try{localStorage.setItem('tide.'+key,value);return true}catch{return false}}
let favorites=new Set();
try{favorites=new Set(JSON.parse(localStorage.getItem('tide.favorites')||'[]'))}catch{}
let clock=freshClock(),sourceLedger;
let ledger, section='overview', issue='', data, stocks=[], market='all', search='', sort=0, asc=false;
let scope='',auditMarket='all',auditTerm=0,auditType='all',auditPage=0,focused,requestId=0,readId=0;
const cache=new Map();
let toastTimer;
function toast(t){clearTimeout(toastTimer);$('#toast').textContent=t;$('#toast').hidden=false;toastTimer=setTimeout(()=>$('#toast').hidden=true,2300)}
function theme(){
 const dark=document.documentElement.dataset.theme==='dark';
 $('#theme').innerHTML=icon(dark?'sun':'moon',20);
 $('#theme').title=dark?'切换浅色':'切换深色';
}
function favorite(p){
 const active=favorites.has(p.id);
 return `<button data-fav="${p.id}" aria-pressed="${active}" class="icon star" title="${active?'移出自选':'加入自选'}" aria-label="${esc(p.name)}${active?'移出自选':'加入自选'}">${icon('star',18)}</button>`;
}
function toggle(id){
 const added=!favorites.has(id);
 if(added)favorites.add(id);else favorites.delete(id);
 const ok=persist('favorites',JSON.stringify([...favorites]));
 toast((added?'已加入自选':'已移出自选')+(ok?'':'，仅本次有效'));
 if(section==='overview'){filters();table()}
 if($('#detail').open){
   if(!added&&section==='overview'&&market==='star')$('#detail').close();
   else $('#detail .star').outerHTML=favorite(focused);
 }
}
async function read(url){
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),10000);
 try{let r=await fetch(url,{cache:'no-store',signal:controller.signal});if(!r.ok)throw Error();return await r.json()}
 finally{clearTimeout(timeout)}
}
const dates=()=>[...ledger.issues].sort().reverse();
async function book(d){
 if(!/^\d{4}-\d\d-\d\d$/.test(d))throw Error();
 if(cache.has(d))return cache.get(d);
 const path='forecast-'+d+'.json';
 const checkBook=b=>{if(b.date!==d||!b.markets?.length)throw Error();hydrate(b);return b};
 const result=await read('./'+path).then(checkBook).catch(()=>read(raw+path).then(checkBook));
 if(result.date!==d||!result.markets?.length)throw Error();
 cache.set(d,result);
 if(cache.size>12)cache.delete(cache.keys().next().value);
 return result;
}
function hydrate(b){
 const rows=ledger.rows.filter(r=>r.issue===b.date&&r.group===official(b.date));
 return b.markets.filter(m=>markets.includes(m.market)).flatMap(x=>x.picks.map(p=>{
  const m=x.market,id=key(m,p.code);
  const targets=terms.map(h=>{
   const row=rows.find(r=>r.market===m&&r.code===p.code&&r.horizon===h);
   const t=p.targets.find(t=>t.sessions===h);
   if(!row||t?.price!==row.estimate||t.date!==row.target||p.base!==row.base)throw Error();
   return {...row,change:pct(row.estimate,row.base)};
  });
  if(!/^[a-zA-Z0-9.-]+$/.test(p.code))throw Error();
  return {...p,m,id,x,targets,d:b.date,cutoff:b.quoteCutoff.slice(11,16)};
 }));
}
function message(text){
 const el=$('#notice');el.hidden=!text;el.textContent=text;
}
function errorPanel(text){
 $('#view').innerHTML=`<div class="box empty"><p>${text}</p><button class="primary" data-reload>重新加载</button>　<a href="${repo}/tree/main/docs">查阅仓库</a></div>`;
 $('#export').disabled=true;
}
async function refresh(manual=false){
 const token=++readId;
 $('#refresh').disabled=true;
 let loaded=false,rendered=false;
 const stamp=Math.floor(Date.now()/60000);
 if(manual)cache.clear();
 lastRead=Date.now();
 await Promise.allSettled(['./',raw].map(async prefix=>{
   const a=await read(prefix+'scoreboard.json?v='+stamp);
   if(token!==readId||!Array.isArray(a?.rows)||!a.rows.every(r=>markets.includes(r.market)&&terms.includes(r.horizon)&&/^\d{4}-\d\d-\d\d$/.test(r.issue)&&/^\d{4}-\d\d-\d\d$/.test(r.target)&&Number.isFinite(r.base)&&r.base>0&&Number.isFinite(r.estimate))||!a?.issues?.length||!a.issues.every(d=>/^\d{4}-\d\d-\d\d$/.test(d))||!a.rows?.length||!a.summary?.length||!Number.isFinite(Date.parse(a.updated)))return;
   loaded=true;
   if(ledger&&Date.parse(a.updated)<=Date.parse(ledger.updated))return;
   const follow=!ledger||issue===dates()[0];
   sourceLedger=a;clock=freshClock();ledger=timeAware(a);
   if(follow||!dates().includes(issue))issue=dates()[0];
   if(!scopeChosen)scope=ledger.rows.some(r=>r.group==='regular')?'regular':'snapshot';
   $('#updated').textContent='核验数据更新于 '+ledger.updated.slice(0,16).replace('T',' ')+' 北京时间';
   message('');
   rendered=true;
   route();
 }));
 if(token!==readId)return;
 if(!rendered&&sourceLedger&&!manual){
  const now=freshClock();
  if(now.A.slice(0,10)!==clock.A.slice(0,10)||ledger.rows.some(r=>r.status==='pending'&&now[r.market]>=r.target+(r.market==='A'?' 15:35':' 16:35'))){
   clock=now;ledger=timeAware(sourceLedger);route();
  }
 }
 $('#refresh').disabled=false;
 if(loaded)message('');
 if(!loaded){
   if(!ledger){$('#meta').textContent='无法读取最新记录';errorPanel('网络连接受限，请稍后重试。')}
   else message('刷新失败，当前显示上次成功加载的数据。');
 }else if(manual){
   message('');
   if(!rendered){clock=freshClock();ledger=timeAware(sourceLedger);route()}
   toast('数据已刷新');
 }
}


function route(){
 if($('#detail').open)$('#detail').close();
 $('#toast').hidden=true;
 $('#export').hidden=['daily','archive'].includes(location.hash.slice(1));
 const hash=location.hash.slice(1);
 if(markets.includes(hash))market=hash;
 section=Object.hasOwn(titles,hash)?hash:'overview';
 document.body.dataset.page=section;
 const token=++requestId;
 document.title=titles[section]+' · 潮汐研究室';
 $('#title').textContent=titles[section];
 $('#tag').hidden=true;
 $$('nav a').forEach(a=>{if(a.hash==='#'+section)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')});
 $('#export').disabled=true;
 if(!ledger)return;
 if(section==='overview')overview(token);
 else if(section==='results')results();
 else if(section==='daily')daily();
 else if(section==='history')renderHistory();
 else archive();
}
function issueSelect(){
 return `<label class="row date">${icon('calendar',16)}<select id="issue" aria-label="选择预测日期">${dates().map(d=>opt(d,d.replaceAll('-',' / '),issue)).join('')}</select>${icon('down',14)}</label>`;
}
async function overview(token){
 $('#meta').innerHTML=issueSelect();
 $('#view').innerHTML='<div class="box empty">正在读取本期预测…</div>';
 try{
   const b=await book(issue);
   if(token!==requestId)return;
   data=b;stocks=hydrate(b);
 }catch{
   if(token===requestId)errorPanel('本期预测与核验数据暂未同步。可切换日期或刷新。');
   return;
 }
 $('#tag').hidden=false;
 $('#tag').textContent=isSeed(issue)?'首期观察':'正式预测';
 $('#meta').innerHTML=issueSelect()+`<span>截至 ${esc(data.quoteCutoff.slice(11,16))} 北京时间</span><i></i><span>${stocks.length} 只科技股</span><i></i><span>${stocks.length*3} 项预测</span>`;
 $('#view').innerHTML=`<div id="leaders" class="trio"></div>
 <div class="toolbar row"><div class="row tabs" id="markets"></div>
 <label class="search row">${icon('search',18)}<input id="find" type="search" aria-label="搜索股票、代码或行业" placeholder="搜索股票、代码或行业" autocomplete="off" value="${esc(search)}"><kbd>/</kbd></label></div>
 <div id="table" class="box"></div>
 <div class="caption row" id="count"></div>
 <div class="section-title row"><h2>市场研判</h2><a href="./forecast-${issue}.json" target="_blank">本期原始数据 ${icon('external',14)}</a></div>
 <div class="trio insights">${data.markets.map(x=>`<article class="box">
   <div class="row">${flag(x.market)}<small>${esc(x.version||'首期观察')}</small></div>
   <h3>${esc(x.title)}</h3><p>${esc(x.view)}</p>
   ${x.review?`<details><summary>复盘与候选比较</summary><p>${esc(x.review)}</p><p>${esc(x.skip)}</p><small>${esc(x.candidates.join(' · '))}</small></details>`:''}
   ${external(x.news,'行业资料')}</article>`).join('')}</div>`;
 filters();table();leaders();
 $('#find').oninput=e=>{search=e.target.value;filters();table()};
}
function leaders(){
 const h=sort||15;
 $("#leaders").dataset.caption=h+" 日预期表现最强 · 每市一只";
 $('#leaders').innerHTML=markets.map(m=>{
   const list=stocks.filter(p=>p.m===m);
   let p=list.sort((a,b)=>target(b,h).change-target(a,h).change)[0];
   let style=`--art:url(./${locations[m]}.svg)`;
   if(!p){
     const last=ledger.rows.filter(r=>r.market===m&&r.group!=='legacy'&&r.issue<issue).at(-1)?.issue;
     return `<div class="box leader ${m}" style="${style}"><div class="eyebrow row"><b>${names[m]}</b></div><h3>本期暂无记录</h3>${last?`<button data-issue="${last}">查看 ${last} ${icon('arrow',14)}</button>`:''}</div>`;
   }
   const r=target(p,h);
   return `<button style="${style}" class="box leader ${m}" data-pick="${p.id}">
    <span class="eyebrow row"><b>${names[m]}</b><i></i>${h} 日${r.change>0?'预期涨幅最高':'预期表现最强'}</span>
    <span class="lead-name">${esc(p.name)}<em>${esc(p.code)}</em></span>
    <span class="lead-change ${color(r.change)}">${plus(r.change)}</span>
    <span class="lead-target">${cash[m]}${fmt(p.base)} ${icon('arrow',15)} ${fmt(r.estimate)}</span>
   </button>`;
 }).join('');
}
function filters(){
 if(!$('#markets'))return;
 $('#markets').innerHTML=['all',...markets,'star'].map(m=>{
   const number=stocks.filter(p=>matches(p,m)&&matchSearch(p)).length;
   return `<button class="row" data-market="${m}" aria-pressed="${market===m}">${m==='star'?icon('star',16)+'自选':names[m]||'全部市场'}<span>${number}</span></button>`;
 }).join('');
}
function matches(p,m){return m==='all'||m===p.m||m==='star'&&favorites.has(p.id)}
function target(p,h){return p.targets[terms.indexOf(h)]}
function matchSearch(p){
 const q=search.trim().toLowerCase().replace(/\s/g,'');
 return [p.name,p.code,p.sector].some(v=>String(v).toLowerCase().replace(/\s/g,'').includes(q));
}
function visible(){
 const arr=stocks.filter(p=>matches(p,market)&&matchSearch(p));
 return sort?arr.sort((a,b)=>(asc?1:-1)*(target(a,sort).change-target(b,sort).change)):arr;
}
function spark(p){
 const vals=[0,...p.targets.map(r=>r.change)];
 const high=Math.max(...vals),low=Math.min(...vals),span=high-low||1;
 const y=v=>high===low?17:29-(v-low)*24/span;
 const pts=vals.map((v,i)=>`${4+31*i},${y(v).toFixed(2)}`).join(' ');
 const grad='fill-'+p.id;
 return `<svg viewBox="0 0 101 34" class="spark ${color(vals[3])}" aria-hidden="true">
  <defs><linearGradient id="${grad}" x2="0%" y2="100%"><stop stop-color="currentColor" stop-opacity=".19"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs>
  <path d="M2 ${y(0)}H99" stroke="var(--sub)" opacity=".48" stroke-dasharray="3 3"/>
  <polygon fill="url(#${grad})" points="4,33 ${pts} 97,33"/>
  <polyline fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" points="${pts}"/>
  ${vals.map((v,i)=>`<circle cx="${4+31*i}" cy="${y(v)}" r="${i===3?2.9:2}" fill="currentColor"/>`).join('')}</svg>`;
}
function progress(p){
 const done=p.targets.filter(isDone), count=done.length, hits=done.filter(r=>r.hit).length;
 const abnormal=p.targets.some(r=>!isDone(r)&&r.status!=='pending');
 if(abnormal)return `<span class="chip warn">待复核</span>`;
 if(!count)return `<span class="chip">${icon('clock',13)}待到期</span>`;
 return `<span class="chip ${hits?'good':''}">${hits}/${count} 命中</span>`;
}
function table(){
 const arr=visible();
 $('#export').disabled=!arr.length;
 $('#export').title='导出当前筛选的 '+arr.length+' 只股票及各期限核验结果';
 $('#table').innerHTML=`<table class="picks">
 <thead><tr><th class="watch"><span class="sr">自选</span></th><th class="stock">股票名称</th><th class="sector">行业</th><th class="base">基准价</th>
 ${terms.map(h=>`<th class="price" aria-sort="${sort!==h?'none':asc?'ascending':'descending'}"><button data-sort="${h}" title="按 ${h} 日预期涨跌幅排序">${h} 日<span>预测</span>${icon(sort===h?asc?'prev':'next':'sort',15)}</button></th>`).join('')}
 <th class="line" title="基准、1 日、3 日、15 日的预期涨跌幅，横轴按期限等距显示">预期走势</th><th class="state">核验进度</th><th class="chev"></th></tr></thead>
 <tbody>${arr.map(p=>`<tr data-pick="${p.id}">
  <td class="watch">${favorite(p)}</td><td class="stock"><button class="stockBtn" data-pick="${p.id}" aria-label="查看${esc(p.name)}详情">${esc(p.name)}</button><div class="code">${flag(p.m)}${esc(p.code)}</div></td>
  <td class="sector">${esc(p.sector)}</td><td class="base" title="${esc(basis(p.m,p.d,p.x.asof,p.cutoff))}">${cash[p.m]}${fmt(p.base)}</td>
  ${p.targets.map(r=>`<td class="price" title="${r.target} · ${status(r)}${isDone(r)?' · 实际 '+plus(pct(r.actual,r.base)):''}"><b>${rateCell(r.change)}</b><small>${fmt(r.estimate)}</small></td>`).join('')}
  <td class="line">${spark(p)}</td><td class="state">${progress(p)}</td><td class="chev">${icon('next',16)}</td>
 </tr>`).join('')}</tbody></table>
 ${arr.length?'':`<div class="empty"><p>${search?'未找到匹配的股票':market==='star'?'本期还没有自选股，点击股票旁的星标即可添加。':'本期该市场没有发布预测。'}</p><button class="primary" data-clear>查看全部股票</button></div>`}`;
 $('#count').innerHTML=`<span>显示 ${arr.length} / ${stocks.length} 只${sort?`　按 ${sort} 日涨跌幅${asc?'升序':'降序'} <button data-sort="0">恢复原序</button>`:''}</span>
 <span>涨跌幅相对基准价 · 走势按期限等距 · 点击股票查看依据和风险</span>`;
}

function drawerChart(p){
 const a='var(--accent)',b='#e49c35',muted='var(--muted)',text='var(--text)',line='var(--line)';
 const cols=['基准',...terms.map(h=>h+' 日')];
 const pred=[0,...p.targets.map(r=>Number.isFinite(r.change)?r.change:null)];
 const real=[0,...p.targets.map(r=>isDone(r)?pct(r.actual,p.base):null)];
 const actual=real.slice(1).some(Number.isFinite);
 const vals=pred.concat(real).filter(Number.isFinite);
 const lo=Math.min(...vals),hi=Math.max(...vals);
 const x=i=>78+99*i, y=v=>hi===lo?64:+(113-98*(v-lo)/(hi-lo)).toFixed(2);
 const label=v=>!Number.isFinite(v)?'—':v===0?'0.00%':plus(v);
 const txt=(px,py,t,c=muted,w=500,size=14)=>`<text x="${px}" y="${py}" fill="${c}" font-weight="${w}" font-size="${size}">${esc(t)}</text>`;
 const path=(d,stroke,width,dash='')=>`<path d="${d}" stroke="${stroke}" stroke-width="${width}" fill="none" stroke-dasharray="${dash||'none'}" stroke-linejoin="round" stroke-linecap="round"/>`;
 const dot=(px,py,c)=>c===a?`<circle cx="${px}" cy="${py}" r="4.1" fill="${a}"/>`:`<circle cx="${px}" cy="${py}" r="6.4" stroke="${b}" stroke-width="2.3" fill="none"/>`;
 function series(vs,c,py){
   // Separate subpaths prevent a suspended or unverified session being interpolated.
   const d=vs.map((v,i)=>Number.isFinite(v)?(Number.isFinite(vs[i-1])?'L':'M')+x(i)+' '+y(v):'').join('');
   return path(d,c,c===a?2.7:2.1,c===a?'':'5 5')+
     vs.map((v,i)=>Number.isFinite(v)&&(i>0||c===a)?dot(x(i),y(v),c):'').join('')+
     dot(8,py-5,c)+txt(31,py,c===a?'预期':'实际',muted,500,13)+
     vs.map((v,i)=>txt(x(i),py,label(v),i&&Number.isFinite(v)?text:muted,c===a?650:500,15)).join('');
 }
 const desc=terms.map((h,i)=>h+' 日预期 '+label(pred[i+1])+(Number.isFinite(real[i+1])?'，实际 '+label(real[i+1]):'，尚未核验')).join('。');
 return `<svg role="img" aria-label="${esc('相对基准涨跌幅，期限等距。'+desc)}" viewBox="0 0 420 ${actual?218:192}" style="display:block;width:100%;height:auto;font-family:inherit;font-variant-numeric:tabular-nums" text-anchor="middle">
   ${cols.map((t,i)=>path('M'+x(i)+' 5V123',line,1)+txt(x(i),147,t)).join('')}
   ${path('M51 '+y(0)+'H402',muted,1,'3 6')}${txt(26,y(0)+5,'0%')}
   ${series(pred,a,177)}${actual?series(real,b,203):''}
 </svg>`;
}

function showStock(p){
 if(!p)return;
 focused=p;
 const drawer=$('#detail'), list=section==='overview'?visible():[],index=list.indexOf(p);
 const controls=index>=0&&list.length>1?`<div class="row"><button data-step="-1" class="icon" aria-label="上一只">${icon('prev')}</button><small>${index+1} / ${list.length}</small><button data-step="1" class="icon" aria-label="下一只">${icon('next')}</button></div>`:'';
 drawer.innerHTML=`<div class="drawer-top row"><button data-close aria-label="关闭详情" class="icon">${icon('close',21)}</button>${controls}${favorite(p)}</div>
 <div class="drawer-body"><div class="row">${flag(p.m)}<strong>${esc(p.code)}</strong><span class="sub">${esc(p.sector)}</span></div>
 <h2 id="drawer-name">${esc(p.name)}</h2>
 <div class="row baseline">${cash[p.m]}${fmt(p.base)}<small>${esc(basis(p.m,p.d,p.x.asof,p.cutoff))} · ${units[p.m]}</small></div>
 <div class="chart">${drawerChart(p)}</div>
 <div class="row tiny"><span>相对基准价的涨跌幅，期限等距显示</span>${progress(p)}</div>
 <table class="target-table"><thead><tr><th>交易日</th><th>目标日期</th><th>预测收盘</th><th>实际收盘</th><th>核验</th></tr></thead>
 <tbody>${p.targets.map(r=>`<tr><td>${r.horizon} 日</td><td>${esc(r.target)}</td><td>${fmt(r.estimate)}</td><td>${isDone(r)?fmt(r.actual):'—'}</td><td class="${isDone(r)?r.hit?'good':'warn':''}">${status(r)}</td></tr>`).join('')}</tbody></table>
 <h3>判断依据</h3><p>${esc(p.analysis)}</p><div class="risk"><b>主要风险</b><p>${esc(p.risk)}</p></div>
 <details><summary>查看${names[p.m]}背景与研究口径</summary><p>${esc(p.x.view)}</p><p>${esc(p.x.review)}</p>
 <small>${esc(p.d)}　${esc(p.x.version||'首期观察')} · ${esc(basis(p.m,p.d,p.x.asof,p.cutoff))}</small></details>
 <div class="row sources">${external(p.source,(p.sourceDate||'')+' 公司资料')}${external(p.history,'历史行情')}${external(p.x.news,'行业背景')}</div>
 <p class="tiny">价格为研究时的情景估计。目标日期按当地交易日列出，停牌、企业行动和重大事件都可能改变结果。</p></div>`;
 if(!drawer.open)drawer.showModal();
 drawer.scrollTop=0;
 drawer.querySelector('[data-close]').focus({preventScroll:true});
}
function step(by){
 const list=visible(),i=list.indexOf(focused);
 if(list.length>1&&i>=0)showStock(list[(i+by+list.length)%list.length]);
}
const scopes={regular:'正式预测 · 累计',recent:'正式预测 · 近 20 个到期日',snapshot:'首期观察 · 单独统计',legacy:'旧单日榜 · 单独统计'};
const fullStats=(rows)=>{
 const v=rows.filter(isDone),n=v.length,pending=rows.filter(r=>r.status==='pending').length;
 const hits=v.filter(r=>r.hit).length;
 return {n,hits,accuracy:n?100*hits/n:null,up:v.filter(r=>r.actual>r.base).length,
 mae:n?v.reduce((s,r)=>s+100*Math.abs(r.actual-r.estimate)/r.base,0)/n:null,pending,missing:rows.length-n-pending};
};
function groupRows(){
 const rows=ledger.rows.filter(r=>r.group===(scope==='recent'?'regular':scope));
 if(scope!=='recent')return rows;
 const windowByGroup=new Map();
 for(const m of markets)for(const h of terms){
  const days=rows.filter(r=>r.market===m&&r.horizon===h&&isDone(r)).map(r=>r.target);
  windowByGroup.set(m+h,new Set([...new Set(days)].sort().slice(-20)));
 }
 return rows.filter(r=>windowByGroup.get(r.market+r.horizon)?.has(r.target));
}
function results(){
 const rows=groupRows(),tot=fullStats(rows);
 $('#meta').innerHTML=`<label class="date row">${icon('filter')}<select aria-label="统计范围" id="scope">${Object.entries(scopes).map(([k,v])=>opt(k,v,scope)).join('')}</select>${icon('down',14)}</label><span>${tot.n} 项已核验</span><i></i><span>${tot.pending} 项待到期</span><i></i><span>${tot.missing} 项待复核</span>`;
 const log=scope==='legacy', horizons=log?[1]:terms;
 const caption={snapshot:'12 月 29 日首期单列。A 股、港股从盘中价起算，美股从 12 月 28 日收盘价起算，目标日从 12 月 30 日起计。',recent:'各市场、各期限独立取最近 20 个已有核验结果的目标日期。',regular:'累计正式预测。首期观察与旧单日榜分别保留。',legacy:'旧单日榜包含盘中观察和常规收盘预测。按各自的原始基准核验，单独展示。'}[scope];
 $('#view').innerHTML=`<div class="box matrix">
 <div class="row titlebar"><h2>方向准确率</h2><small>点击任一组查看明细</small></div>
 <table><thead><tr><th>市场</th>${horizons.map(h=>`<th>${log?'旧单日榜':h+' 个交易日'}</th>`).join('')}</tr></thead><tbody>
 ${markets.map(m=>`<tr><th>${flag(m)}</th>${horizons.map(h=>{
   const subset=rows.filter(r=>r.market===m&&r.horizon===h);
   const v=fullStats(subset);
   const nextDue=subset.filter(r=>r.status==='pending').map(r=>r.target).sort()[0];
   return `<td><button class="metric" data-group="${m}-${h}"><b>${percent(v.hits,v.n)}</b>
    ${v.n?`<small>${v.hits} / ${v.n} 命中</small><small>恒涨 ${percent(v.up,v.n)}</small><small>误差 ${v.mae.toFixed(2)}</small>`:v.pending+v.missing?'':'<small>暂无样本</small>'}
    ${v.pending?`<small>${v.pending} 待到期</small><small>${nextDue}</small>`:''}${v.missing?`<small class="warn">${v.missing} 待复核</small>`:''}</button></td>`;
 }).join('')}</tr>`).join('')}</tbody></table>
 <p class="fine">${caption}</p></div>
 <div class="section-title row" id="audit-title"><h2>逐项核验</h2><div class="row choices">
 <select id="auditMarket" aria-label="过滤市场">${['all',...markets].map(k=>opt(k,names[k]||'全部市场',auditMarket)).join('')}</select>
 <select id="auditTerm" aria-label="过滤期限">${[0,...horizons].map(k=>opt(k,k?k+' 日':'全部期限',auditTerm)).join('')}</select>
 <select id="auditType" aria-label="过滤状态">${Object.entries({all:'全部状态',verified:'已核验',hit:'命中',miss:'未命中',pending:'待到期',error:'待复核'}).map(([k,v])=>opt(k,v,auditType)).join('')}</select>
 </div></div>
 <div id="log" class="box"></div>
 <details class="box explainer"><summary>统计方法与版本比较</summary>
 <p>将预计与实际收盘价分别同原基准价对比，涨、跌、平完全一致才算命中。每只股票每期每期限计一次。命中数除以已核验数得到方向准确率。恒涨基线为同批股票实际上涨的比例，误差为预测涨跌幅与实际涨跌幅的平均绝对差，单位为百分点。</p>
 <p>未到期、报价缺失、来源冲突及疑似除权记录均不计入分母。跨期预测可能共享行情，样本之间存在相关性。80% 是研究目标，尚不能作为未来表现的承诺。</p>
 ${ledger.summary.filter(x=>x.group==='regular'&&Object.keys(x.versions||{}).length).map(x=>`<p>${names[x.market]} ${x.horizon} 日 · 正式累计　${Object.entries(x.versions).map(([v,a])=>esc(v)+' 命中 '+a.hits+'/'+a.n).join('，')}。近 20 个到期日内，五日涨超 8% 且预期继续上涨的样本共 ${x.heatTest.n} 条，原判断命中 ${x.heatTest.original} 条，反向判断命中 ${x.heatTest.reverse} 条。</p>`).join('')}</details>`;
 audit();
}
function filteredAudit(){
 return groupRows().filter(r=>(auditMarket==='all'||auditMarket===r.market)&&(!auditTerm||r.horizon===auditTerm)&&
   (auditType==='all'||auditType===r.status||auditType==='error'&&!isDone(r)&&r.status!=='pending'||auditType==='hit'&&isDone(r)&&r.hit||auditType==='miss'&&isDone(r)&&!r.hit))
   .sort((a,b)=>Number(a.status==='pending')-Number(b.status==='pending')||(a.status==='pending'?1:-1)*a.target.localeCompare(b.target)||b.issue.localeCompare(a.issue));
}
function audit(){
 const arr=filteredAudit(),size=15,pages=Math.max(1,Math.ceil(arr.length/size));
 auditPage=Math.min(auditPage,pages-1);
 $('#export').disabled=!arr.length;
 $('#export').title='导出筛选后的 '+arr.length+' 项核验明细';
 $$('.metric').forEach(b=>b.setAttribute('aria-pressed',b.dataset.group===auditMarket+'-'+auditTerm));
 $('#log').innerHTML=arr.length?`<table class="audit"><thead><tr><th>股票</th><th class="wide">发布日</th><th>期限 / 目标日</th><th class="wide">基准价</th><th>预测</th><th>实际</th><th>结果</th></tr></thead><tbody>
 ${arr.slice(auditPage*size,(auditPage+1)*size).map(r=>`<tr><td><b>${esc(r.name)}</b><small>${names[r.market]} · ${esc(r.code)}</small><small class="narrow">${r.issue} 发布</small></td><td class="wide">${r.issue}</td><td>${r.group==='legacy'&&r.version==='live'?'盘中':r.horizon+' 日'}<small>${r.target}</small></td><td class="wide">${cash[r.market]}${fmt(r.base)}</td>
 <td>${rateCell(pct(r.estimate,r.base))}<small>${fmt(r.estimate)}</small></td>
 <td>${isDone(r)?rateCell(pct(r.actual,r.base))+'<small>'+fmt(r.actual)+'</small>':'—'}</td>
 <td class="${isDone(r)?r.hit?'good':'warn':'sub'}">${status(r)}</td></tr>`).join('')}</tbody></table>
 <div class="pager row"><span>共 ${arr.length} 项</span><button class="icon" aria-label="上一页" data-page="-1" ${auditPage?'':'disabled'}>${icon('prev')}</button>${auditPage+1} / ${pages}<button class="icon" aria-label="下一页" data-page="1" ${auditPage+1<pages?'':'disabled'}>${icon('next')}</button></div>`:
 '<div class="empty">该范围暂无记录，可切换统计范围或筛选条件。</div>';
}
function archive(){
 $('#meta').innerHTML=`<span>共 ${dates().length} 期</span><i></i><span>原始预测、历史报告与研究方法</span>`;
 $('#view').innerHTML=`<section class="box archive"><div class="row titlebar"><h2>每日预测记录</h2><small>按发布日期倒序</small></div><div class="archive-list">
 ${dates().map(d=>{
   const rows=ledger.rows.filter(r=>r.issue===d&&r.group===official(d)),m=[...new Set(rows.map(r=>r.market))];
   return `<div class="row"><button data-issue="${d}">${d} ${icon('next',15)}</button><span>${isSeed(d)?'首期观察':m.map(k=>names[k]).join(' · ')} </span><small>${rows.filter(isDone).length} / ${rows.length} 已核验</small><a href="./forecast-${d}.json" target="_blank">JSON ${icon('external',13)}</a></div>`;
 }).join('')}</div></section>
 <h2 class="section-title">研究方法</h2>
 <div class="trio insights">${[
 ['01','分行业筛选','检查交易日与量价。对比近五日相对强度、收盘在日内区间的位置，两路筛选后合并候选。'],
 ['02','逐股研究','阅读近期公司披露、财报和行业消息，比较同业、预期差与反面证据。每个市场选五只，分期限估计收盘价。'],
 ['03','到期核验','腾讯与 Stock Analysis 双源核价，核对目标日的涨跌方向和幅度。复盘错误，记录版本变化，仅对未来应用调整。']
 ].map(([n,h,p])=>`<div class="box"><b class="number">${n}</b><h3>${h}</h3><p>${p}</p></div>`).join('')}</div>
 <div class="box explainer"><h3>交易日和基准价</h3><p>正式期以最近常规收盘价为基准。A 股和港股从下一个交易日开始计数，美股从发布当晚尚未开盘的交易日起计数。每个市场独立跳过休市日。盘中首期、旧单日榜单独核验。</p>
 <div class="sources row">${external(repo+'/blob/main/RESEARCH.md','研究规范')}${external(repo+'/blob/main/screen.py','初筛程序')}${external(repo+'/blob/main/settle.py','核验程序')}${external(repo+'/blob/main/docs/scoreboard.json','核验数据')}</div></div>
 <h2 class="section-title">历史专题</h2>
 <div class="box archive-list">${[['forecast-2026-12-29','三地科技股 · 首期原文'],['daily-archive','三地科技股 · 旧单日榜'],['legacy','A 股 · 早期量价研究'],['cmb','招商银行 · 多期限研究'],['archive-001','招商银行 · 双周盲测']].map(([url,t])=>`<a class="row" href="./${url}.html">${t}${icon('next')}</a>`).join('')}</div>`;
}


function exportCSV(){
 const rows=section==='overview'?visible().flatMap(p=>p.targets):section==='history'?historyRows():filteredAudit();
 if(!rows.length)return;
 const items=[['发布日期','类别','市场','货币','股票','代码','基准时点','基准价','期限(交易日)','目标日','预测收盘','预期涨跌(%)','方向','实际收盘','实际涨跌(%)','核验状态','绝对误差(百分点)','版本']];
 for(const r of rows){
   const ok=isDone(r);
   const ref=r.group==='legacy'?(r.version==='live'?r.issue+' 盘中':r.asof+' 收盘'):basis(r.market,r.issue,r.asof);
   items.push([r.issue,scopes[r.group]||groupLabel(r.group),names[r.market],units[r.market],r.name,r.code,ref,r.base,r.horizon,r.target,r.estimate,+pct(r.estimate,r.base).toFixed(4),dir(r.estimate,r.base),ok?r.actual:'',ok?+pct(r.actual,r.base).toFixed(4):'',status(r),ok?+(100*Math.abs(r.actual-r.estimate)/r.base).toFixed(4):'',r.version]);
 }
 const field=v=>'"'+(typeof v==='string'&&/^\s*[=+@-]/.test(v)?"'":'')+String(v).replaceAll('"','""')+'"';
 const file=new Blob(['\uFEFF'+items.map(row=>row.map(field).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'});
 const a=document.createElement('a');a.href=URL.createObjectURL(file);
 a.download='潮汐研究室-'+(section==='overview'?issue:section==='history'?'历史-'+historyGroup:scope+'-'+ledger.checkedDate)+'.csv';a.click();
 setTimeout(()=>URL.revokeObjectURL(a.href),2000);
}
function resetAudit(){auditMarket='all';auditTerm=0;auditType='all';auditPage=0}
function gotoIssue(d){
 issue=d;market='all';search='';sort=0;
 if(location.hash!=='#overview')location.hash='overview';else route();
 window.scrollTo(0,0);
}
function focusAt(q){$(q)?.focus({preventScroll:true})}
function stockFilter(m){
 market=m;
 history.replaceState(null,'','#'+(markets.includes(m)?m:'overview'));
 filters();table();focusAt(`[data-market="${m}"]`);
}
function action(e){
 const b=e.target.closest('button,[data-pick]');
 if(!b)return;
 const d=b.dataset;
 if(d.reload!==undefined){refresh(true);return}
 if(d.close!==undefined){$('#detail').close();return}
 if(d.step){step(+d.step);return}
 if(d.dailyTerm){dailyTerm=+d.dailyTerm;daily();focusAt('[data-daily-term="'+dailyTerm+'"]');return}
 if(d.dayPick){showFromDaily(d.dayPick,d.date);return}
 if(d.historyLink){
   historyChoice(d.historyLink,d.day);
   if(section!=='history')location.hash='history';else{renderHistory();window.scrollTo(0,0)}
   return
 }
 if(d.issueDate||d.trend){historyDate=d.issueDate||d.trend;onlyMiss=false;renderHistory();focusAt(d.trend?'.bars [aria-pressed=true]':'.dayChoices [aria-pressed=true]');return}
 if(d.missed!==undefined){
   onlyMiss=!!+d.missed;
   $$('[data-missed]').forEach(x=>x.setAttribute('aria-pressed',x===b));
   drawHistoryTable(issueBreakdown(historyRows()).find(day=>day.date===historyDate));return
 }
 if(d.dayMarket){issue=d.date;search='';market=d.dayMarket;sort=0;location.hash=market;return}
 if(d.review){scope=d.review;scopeChosen=true;resetAudit();if(d.errors!==undefined)auditType='error';location.hash='results';return}
 if(d.issue){gotoIssue(d.issue);return}
 if(d.pick){showStock(stocks.find(p=>p.id===d.pick));return}
 if(d.fav){
   toggle(d.fav);
   const q=$('#detail').open?'#detail .star':`.picks [data-fav="${d.fav}"]`;
   focusAt($(q)?q:'[data-market="star"]');return
 }
 if(d.market){stockFilter(d.market);return}
 if(d.clear!==undefined){search='';$('#find').value='';stockFilter('all');return}
 if(d.sort!==undefined){
   const h=+d.sort;
   if(sort===h&&asc){sort=0;asc=false}
   else{asc=sort===h;sort=h}
   table();leaders();focusAt(`.picks [data-sort="${h||15}"]`);return
 }
 if(d.group){
   resetAudit();
   const [m,h]=d.group.split('-');
   auditMarket=m;auditTerm=+h;
   $('#auditMarket').value=m;$('#auditTerm').value=h;$('#auditType').value='all';
   audit();$('#audit-title').scrollIntoView({block:'start'});return
 }
 if(d.page){auditPage+=+d.page;audit();$('#audit-title').scrollIntoView({block:'start'});return}
}
$$('[data-icon]').forEach(el=>el.insertAdjacentHTML('afterbegin',icon(el.dataset.icon,el.dataset.icon==='github'?20:16)));
$('#theme').onclick=()=>{
 const root=document.documentElement;
 root.dataset.theme=root.dataset.theme==='dark'?'light':'dark';persist('theme',root.dataset.theme);theme();
};
$('#refresh').onclick=()=>refresh(true);
$('#export').onclick=exportCSV;
$('.skip').onclick=e=>{e.preventDefault();$('#content').focus()};
document.addEventListener('change',e=>{
 const {id,value}=e.target;
 if(['historyGroup','historyMarket','historyTerm'].includes(id)){
   if(id==='historyGroup')historyChoice(value);
   if(id==='historyMarket')historyMarket=value;
   if(id==='historyTerm')historyTerm=+value;
   historyDate='';onlyMiss=false;renderHistory();focusAt('#'+id);return
 }
 if(id==='issue'){issue=value;route();return}
 if(id==='scope'){scope=value;scopeChosen=true;resetAudit();results();focusAt('#scope');return}
 if(id==='auditMarket')auditMarket=value;
 else if(id==='auditTerm')auditTerm=+value;
 else if(id==='auditType')auditType=value;
 else return;
 auditPage=0;audit();
});
document.addEventListener('click',action);
document.addEventListener('keydown',e=>{
 if(e.metaKey||e.ctrlKey||e.altKey)return;
 if($('#detail').open){
   if(['ArrowLeft','ArrowRight'].includes(e.key))step(e.key==='ArrowLeft'?-1:1);
 }else if(e.key==='/'&&$('#find')&&!e.target.matches('input,select')){
   e.preventDefault();$('#find').focus()
 }
});
$('#detail').onclick=e=>{if(e.target===$('#detail')&&e.clientX<$('#detail').getBoundingClientRect().left)$('#detail').close()};
window.addEventListener('hashchange',()=>{$('#detail').close();route();window.scrollTo(0,0)});
let scopeChosen=false;



function localStamp(timeZone){
 const parts=Object.fromEntries(new Intl.DateTimeFormat('en-US',{timeZone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(new Date()).map(p=>[p.type,p.value]));
 return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}`;
}
function freshClock(){
 const bj=localStamp('Asia/Shanghai');
 return {A:bj,HK:bj,US:localStamp('America/New_York')};
}
function groupLabel(g){return {regular:'正式预测',snapshot:'首期观察',legacy:'旧单日榜'}[g]||earlier[g]?.label||''}
// Daily publication and settlement use Beijing time. Target dates use the exchange calendar.
let dailyTerm=1, historyGroup='', historyMarket='all', historyTerm=0, historyDate='', onlyMiss=false;
const statGroups=['regular','snapshot','legacy'];
const shortDate=d=>d.slice(5).replace('-','/');
const tally=(rows,k)=>rows.filter(r=>r.group===k);
const record=(r)=>`${r.market}/${r.code}/${r.target}`;
const checkedAt=r=>ledger.verified?.[record(r)]?.checked||'';
const uniqueStocks=rows=>new Set(rows.map(r=>key(r.market,r.code))).size;
function issueBreakdown(rows){
 const days=new Map();
 for(const r of rows){
  if(!days.has(r.issue))days.set(r.issue,[]);
  days.get(r.issue).push(r);
 }
 return [...days].sort(([a],[b])=>b.localeCompare(a)).map(([date,rows])=>({date,rows,...fullStats(rows)}));
}
function daily(){
 const today=clock.A.slice(0,10), updated=ledger.updated.slice(0,16).replace('T',' ');
 const all=ledger.rows.filter(r=>r.issue<=today);
 const published=all.filter(r=>r.group!=='legacy'&&r.issue===today);
 const verified=all.filter(r=>isDone(r)&&checkedAt(r).slice(0,10)===today);
 const needs=all.filter(r=>!isDone(r)&&r.status!=='pending');
 const upcoming=new Map();
 for(const r of all.filter(r=>r.status==='pending').sort((a,b)=>a.target.localeCompare(b.target))){
   if(!upcoming.has(r.target))upcoming.set(r.target,[]);
   upcoming.get(r.target).push(r);
 }
 const kpi=(symbol,caption,value,unit,note,cls)=>`<div class="dayStat ${cls}"><span class="symbol">${icon(symbol,20)}</span><div><span>${caption}</span><strong>${value}<small>${unit}</small></strong><small data-short="${published.length} 项预测">${note}</small></div></div>`;
 const hh=fullStats(verified), stocks=uniqueStocks(published), nMarkets=new Set(published.map(r=>r.market)).size;
 const buckets=statGroups.filter(g=>tally(verified,g).length);
 $('#meta').innerHTML=`${icon('calendar',16)}<span>${today} 北京时间</span><i></i><span>数据更新 ${updated.startsWith(today)?updated.slice(-5):updated}</span>`;
 $('#view').innerHTML=`<section class="box dailyStats" aria-label="今日摘要">
 ${kpi('reports','今日发布',stocks,'只',nMarkets?`${nMarkets} 个市场 · ${published.length} 项预测`:'暂无新预测','A')}
 ${kpi('done','今日核验',hh.n,'项',buckets.length>1?buckets.length+' 个批次':buckets.length?buckets.map(groupLabel).join(' · '):'暂无新结果','HK')}
 ${kpi('aim','方向命中',hh.hits,'项',hh.n?`${hh.n-hh.hits} 项未命中`:'等待核验','US')}
 ${kpi('clock','待复核',needs.length,'项',needs.length?'查看下方异常记录':'暂无异常',needs.length?'alert':'neutral')}
 </section>
 ${needs.length?`<div class="warningBox row">待复核 ${needs.length} 项，含 ${needs.filter(r=>r.status==='late').length} 项逾期。${statGroups.filter(g=>tally(needs,g).length).map(g=>`<button data-review="${g}" data-errors>${groupLabel(g)} ${icon('arrow',14)}</button>`).join('')}</div>`:''}
 <div class="dayGrid">
 <section class="box heat"><div class="row reportHead"><h2>今日预测</h2><div class="switch row">${terms.map(h=>`<button data-daily-term="${h}" aria-pressed="${h===dailyTerm}">${h} 日</button>`).join('')}</div></div>
 <div id="forecastHeat">${markets.map(m=>{
   const arr=published.filter(r=>r.market===m&&r.horizon===dailyTerm).sort((a,b)=>pct(b.estimate,b.base)-pct(a.estimate,a.base));
   const last=all.filter(r=>r.market===m&&r.group!=='legacy').map(r=>r.issue).sort().at(-1);
   const bulls=arr.filter(r=>r.estimate>r.base).length;
   const valid=arr.length===5&&uniqueStocks(arr)===5;
   return `<div class="heatRow ${m}"><button class="marketJump" data-day-market="${m}" data-date="${last||''}" ${last?'':'disabled'}><strong>${names[m]} ${icon('next',14)}</strong><small>${arr.length?valid?`${bulls} 只看涨`:'记录不全':last?`上期 ${shortDate(last)}`:'未发布'}</small>${arr.length?`<small class="dueDate">${shortDate(arr[0].target)} 到期</small>`:''}</button>
    <div class="tiles">${arr.length?arr.map(r=>{
      const move=pct(r.estimate,r.base);
      return `<button class="tile ${color(move)}" data-day-pick="${esc(key(m,r.code))}" data-date="${today}" title="${esc(r.name)} · 目标日 ${r.target}"><span>${esc(m==='US'?r.code:r.name)}</span><b>${plus(move)}</b></button>`
    }).join(''):'<div class="noDay">今日暂未发布</div>'}</div></div>`;
 }).join('')}</div>
 <div class="heatFoot row"><span class="row"><span class="dotKey up"></span>看涨<span class="dotKey down"></span>看跌</span><small>相对基准价 · 点击股票查看依据</small></div>
 </section>
 <section class="box calendarList"><div class="row reportHead"><h2>接下来核验</h2><small>按当地收盘日</small></div>
 <ol>${[...upcoming].slice(0,5).map(([day,rows])=>{
   const ms=markets.filter(m=>rows.some(r=>r.market===m));
   const tags=[...new Set(rows.map(r=>r.group==='legacy'?'旧单日榜':r.horizon+' 日'))].sort((a,b)=>parseInt(a)-parseInt(b));
   return `<li><time datetime="${day}" title="${day}">${shortDate(day)}</time><div>${ms.map(m=>names[m]).join(' · ')}<small>${tags.join(' / ')}</small></div><strong>${rows.length} 项</strong></li>`
 }).join('')||'<li class="sub">暂无待到期预测</li>'}</ol>
 ${upcoming.size>5?'<a href="#results">查看全部待到期记录 →</a>':''}</section></div>
 <section class="box settlements"><div class="row reportHead"><h2>今日核验结果</h2><a href="#history">历史准确率 ${icon('arrow',16)}</a></div>
 ${buckets.map(g=>{
   const subset=tally(verified,g), t=fullStats(subset);
   return `<div class="dayResult"><div><b>${groupLabel(g)}</b><small>${subset.map(checkedAt).sort().at(-1).slice(11,16)} 核验</small></div>
    <div class="dayTicks">${markets.map(m=>{
      const part=subset.filter(r=>r.market===m), count=fullStats(part);
      if(!part.length)return '';
      return `<span>${names[m]}<span class="tickset">${part.length<=15?part.map(r=>`<span class="outcome ${r.hit?'right':'wrong'}" title="${esc(r.name)} · ${r.horizon} 日 · ${status(r)}">${icon(r.hit?'tick':'close',14)}</span>`).join(''):''}</span><b>${count.hits}/${count.n}</b></span>`
    }).join('')}</div>
    <button data-history-link="${g}" data-day="${subset.map(r=>r.issue).sort().at(-1)}">${t.hits} 对 · ${t.n-t.hits} 错 ${icon('next',15)}</button></div>`
 }).join('')||'<p>今天还没有新的核验结果。</p>'}
 </section>
 <details class="dailyNotes"><summary>更新时间与任务记录</summary>
 <p>按北京时间汇总当天新发布的预测和新核验的结果。休市不补发。待复核包括逾期、缺价、报价冲突与疑似除权，均暂不计入准确率。</p>
 <p>计划在开市日 16:37 准备候选，18:00 开始研判，19:30 检查发布并汇报。每天 06:17、16:53、20:13 计划核对收盘价。实际执行可能延迟。</p>
 <div class="row sources">${external(repo+'/actions/workflows/next-day.yml','候选任务')}${external(repo+'/actions/workflows/verify-forecasts.yml','核验任务')}${external(repo+'/commits/main/','提交历史')}</div></details>`;
}

// Frozen A-share archives. Fields are code, company, base, forecast, close.
 // Source commits are retained for comparison. Older overlapping lists never enter the live ledger.
const earlier={
 dir3:{"label":"方向版 V3","hash":"f81f06f63b645d3fdb999f400d601b284a74bc46","issue":"2026-12-28","target":"2026-12-29","picks":[["603019","中科曙光",77.22,77.3,79.68],["300059","东方财富",17.95,17.97,17.9],["300750","宁德时代",208.88,209.41,206.71],["002281","光迅科技",88.78,89.64,89.94],["002463","沪电股份",67.55,67.73,68.58]]},
 vol2:{"label":"量价版 V2","hash":"91c719a368148f674b402be980fcc0ee15f13046","issue":"2026-12-28","target":"2026-12-29","picks":[["300750","宁德时代",208.88,209.01,206.71],["300059","东方财富",17.95,17.96,17.9],["002281","光迅科技",88.78,89.0,89.94],["603019","中科曙光",77.22,77.24,79.68],["300308","中际旭创",369.02,369.26,382.32]]},
 early:{"label":"早期量价版","hash":"0fdd862e2b7fe9ec599b1b5222a761b643cdcd3e","issue":"2026-12-25","target":"2026-12-28","picks":[["688981","中芯国际",115.5,116.15,109.55],["002415","海康威视",36.76,36.84,36.55],["688111","金山办公",218.73,219.4,212.7],["300059","东方财富",17.98,18.0,17.95],["300033","同花顺",196.4,196.76,192.9]]}
};
function batch(g){
 const archive=earlier[g];
 if(!archive)return tally(ledger.rows,g);
 return archive.picks.map(([code,name,base,estimate,actual])=>({
   issue:archive.issue,asof:archive.issue,market:'A',code,name,base,estimate,actual,
   group:g,version:archive.label,target:archive.target,horizon:1,status:'verified',
   hit:dir(estimate,base)===dir(actual,base)
 }));
}
function historyRows(){
 return batch(historyGroup).filter(r=>(historyMarket==='all'||historyMarket===r.market)&&(!historyTerm||historyTerm===r.horizon));
}
function historyChoice(g,d=''){
 historyGroup=g;historyDate=d;historyMarket=earlier[g]?'A':'all';historyTerm=g==='legacy'||earlier[g]?1:0;onlyMiss=false;
}
function renderHistory(){
 const groups=statGroups.filter(g=>ledger.rows.some(r=>r.group===g)).concat(Object.keys(earlier));
 if(!groups.includes(historyGroup))historyChoice(groups.find(g=>ledger.rows.some(r=>r.group===g&&isDone(r)))||groups[0]);
 const previous=earlier[historyGroup], old=historyGroup==='legacy'||!!previous, list=historyRows(), days=issueBreakdown(list), total=fullStats(list);
 const focus=days.find(day=>day.date===historyDate)||days.find(day=>day.n)||days[0];
 historyDate=focus?.date||'';
 const choices=(id,label,opts,value,disabled=false)=>`<label class="date row">${icon(id==='historyTerm'?'clock':id==='historyGroup'?'reports':'filter',15)}<select id="${id}" aria-label="${label}" ${disabled?'disabled':''}>${opts.map(([k,v])=>opt(k,v,value)).join('')}</select>${icon('down',14)}</label>`;
 $('#meta').innerHTML=choices('historyGroup','预测批次',groups.map(g=>[g,groupLabel(g)]),historyGroup)+
   choices('historyMarket','记录市场',(previous?['A']:['all',...markets]).map(m=>[m,names[m]||'全部市场']),historyMarket,!!previous)+
   choices('historyTerm','预测期限',(old?[1]:[0,...terms]).map(h=>[h,historyGroup==='legacy'?'单日':h?h+' 日':'全部期限']),historyTerm,old);
 $('#export').disabled=!list.length;
 $('#export').title='导出当前批次与筛选范围的全部 '+list.length+' 条预测记录';
 const other=groups.filter(g=>g!==historyGroup).map(g=>{
   const subset=batch(g), s=fullStats(subset);
   return `<button data-history-link="${g}"><span>${groupLabel(g)}<small>${earlier[g]?shortDate(earlier[g].issue)+' · ':''}${s.n?`命中 ${s.hits} / ${s.n}`:s.pending?`${s.pending} 项待到期`:`${s.missing} 项待复核`}</small></span>${icon('next',15)}</button>`;
 }).join('');
 const explain=previous?(historyGroup==='early'?'早期 A 股量价记录，独立统计。':'12 月 28 日两版有 4 只重叠，独立统计。'):old?'旧榜含盘中预测，独立统计。':historyGroup==='snapshot'?'首期含盘中预测，独立统计。':'按各市场交易日核验。';
 $('#view').innerHTML=`<div class="historyGrid">
 <aside><section class="box issues">
 <div class="reportHead row"><h2>逐日成绩</h2><small>按发布日</small></div>
 <div class="dayChoices">${days.map(day=>`<button data-issue-date="${day.date}" aria-pressed="${historyDate===day.date}"><span>${day.date}<small>${day.n?`${day.hits} / ${day.n} 命中`:day.missing?`${day.missing} 项待复核`:`${day.pending} 项待到期`}</small></span><strong> ${percent(day.hits,day.n)}</strong></button>`).join('')||'<p>暂无该市场的记录</p>'}</div>
 ${days.length>1?`<div class="sumLine">累计 ${total.hits} / ${total.n} 命中 <strong>${percent(total.hits,total.n)}</strong></div>`:''}</section>
 <section class="box otherGroups"><h3>其他批次</h3>${other}
 </section></aside>
 <div class="historyMain">${focus?drawScore(focus,explain,days):'<div class="box empty">当前筛选没有记录，请切换市场或批次。</div>'}</div>
 </div>
 <details class="dailyNotes"><summary>准确率怎么算？</summary><p>按预测发布日分组，每只股票每个期限各计一项。以发布时的基准价为准，涨、平、跌方向相同才算命中。方向准确率为命中数除以已核验数，累计按总项数加权。未到期、逾期或报价异常不参与计算。多期限可能共享行情，并非独立样本。</p><p>“全部看涨”是同一批已核验股票中实际上涨的比例。误差是预测与实际涨跌幅之差的绝对值，按项取均值。首期观察、旧单日榜和早期 A 股版本独立展示。早期 A 股记录按腾讯与 Stock Analysis 双源复核。基准为发布日收盘价，按原始预测对比下一交易日的收盘价。12 月 28 日的两个版本各自计分。历史结果不代表未来收益。</p>
 <div class="sources row">${external(repo+'/commits/main/docs/','查看提交时间')}${external(repo+'/blob/main/settle.py','核验规则')}${external(repo+'/blob/main/docs/scoreboard.json','核验数据')}</div></details>`;
 const button=$('.dayChoices [aria-pressed=true]');
 if(button){
  const parent=button.parentElement;
  parent.scrollTop=button.offsetTop-parent.offsetTop;
  parent.scrollLeft=button.offsetLeft-parent.offsetLeft;
 }
 if(focus)drawHistoryTable(focus);
}
function diagnose(rows){
 const done=rows.filter(isDone);
 if(!done.length)return '';
 const misses=done.filter(r=>!r.hit);
 if(!misses.length)return '已核验的方向全部命中。';
 const mistakes=new Map();
 for(const r of misses){
  const kind='预测'+dir(r.estimate,r.base)+'、实际'+dir(r.actual,r.base);
  mistakes.set(kind,(mistakes.get(kind)||0)+1);
 }
 const [kind,n]=[...mistakes].sort((a,b)=>b[1]-a[1])[0];
 const deviation=r=>Math.abs(pct(r.estimate,r.base)-pct(r.actual,r.base));
 const worst=misses.reduce((a,b)=>deviation(a)>deviation(b)?a:b);
 return `${n} 项${kind}。误判中偏差最大的是 ${esc(worst.name)}${worst.group==='legacy'?'':`（${worst.horizon} 日）`}，预计 ${plus(pct(worst.estimate,worst.base))}，实际 ${plus(pct(worst.actual,worst.base))}。`;
}
function accuracyChart(days){
 const data=days.filter(d=>d.n).slice(0,20).reverse();
 if(data.length<2)return '';
 return `<section class="trend"><div class="row"><b>近 ${data.length} 个有结果的发布日</b><small>柱高为准确率 · 横线为 50%</small></div>
 <div class="bars">${data.map(d=>{
  const note=`${d.date} · 命中 ${d.hits}/${d.n} · ${percent(d.hits,d.n)}`;
  return `<button data-trend="${d.date}" aria-pressed="${d.date===historyDate}" aria-label="${note}" title="${note}"><span style="height:${d.accuracy}%"></span></button>`;
 }).join('')}</div><div class="row"><small>${data[0].date}</small><small>${data.at(-1).date}</small></div></section>`;
}

function drawScore(day,explain,days){
 const {date,rows,n,hits,pending,missing,mae,up}=day, rate=percent(hits,n), diff=n?100*(hits-up)/n:0;
 const next=rows.filter(r=>r.status==='pending').map(r=>r.target).sort()[0];
 const source=earlier[historyGroup]?repo+'/blob/'+earlier[historyGroup].hash+'/docs/tech.json':historyGroup==='legacy'?repo+'/blob/862f5f7d518ff3f712b967f5b03384fd05674507/docs/research.json':'./forecast-'+date+'.json';
 const msg=!n?next?'最早 '+next+' 到期，未到期不计分。':'暂无有效收盘价，待复核。':
   `若全部看涨，准确率为 ${percent(up,n)}，${hits===up?'与预测持平':`预测${diff>0?'高':'低'} ${Math.abs(diff).toFixed(1)} 个百分点`}。平均绝对误差 ${mae.toFixed(2)} 个百分点。`;
 return `<section class="box verdict">
 <div class="row reportHead"><h2>${date} <span>${groupLabel(historyGroup)}</span></h2><a href="${source}" target="_blank" rel="noopener">原始预测 ${icon('external',14)}</a></div>
 <div class="scoreSplit">
 <div id="historyScore"><div class="ring" style="--arc:${n?100*hits/n:0}%;--rest:${n?'var(--miss)':'var(--line)'}"><div><b>${rate}</b><small>方向准确率</small></div></div>
 <div class="scoreKey"><span><em class="hitDot"></em>命中 <strong>${hits}</strong></span><span><em class="missDot"></em>未命中 <strong>${n-hits}</strong></span><span><em></em>待到期 <strong>${pending}</strong></span>${missing?`<span class="warn"><em></em>待复核 <strong>${missing}</strong></span>`:''}</div></div>
 <div class="perMarket">${markets.filter(m=>historyMarket==='all'||m===historyMarket).map(m=>{
   const part=rows.filter(r=>r.market===m), s=fullStats(part);
   return `<div>${flag(m)}<span>${s.n?`${s.hits} / ${s.n} 命中`:!part.length?'未发布':s.missing?'待复核':'待到期'}</span><b>${percent(s.hits,s.n)}</b></div>`;
 }).join('')}</div></div>
 <div class="scoreNote">${n?`<strong>${diagnose(rows)}</strong>`:''}${msg}<small> ${explain}</small></div>${accuracyChart(days)}</section>
 <div class="row reportHead ledgerHead"><h2>逐股对照</h2><div class="switch row"><button data-missed="0" aria-pressed="${!onlyMiss}">全部 ${rows.length}</button><button data-missed="1" aria-pressed="${onlyMiss}">只看错的 ${n-hits}</button></div></div>
 <div class="box" id="historyLog"></div>`;
}
function drawHistoryTable(day){
 const arr=day.rows.filter(r=>!onlyMiss||isDone(r)&&!r.hit).sort((a,b)=>markets.indexOf(a.market)-markets.indexOf(b.market)||a.horizon-b.horizon||Number(!isDone(a))-Number(!isDone(b)));
 $('#historyLog').innerHTML=arr.length?`<table><thead><tr><th>股票</th><th>目标日</th><th class="full">基准价</th><th>预测</th><th>实际</th><th>结果</th></tr></thead>
 <tbody>${arr.map(r=>`<tr>
 <td><strong>${esc(r.name)}</strong><small>${names[r.market]} · ${esc(r.code)}</small></td>
 <td>${r.group==='legacy'&&r.version==='live'?'盘中':r.horizon+' 日'}<small><span class="full">${r.target.slice(0,5)}</span>${r.target.slice(5)}</small></td><td class="full">${cash[r.market]}${fmt(r.base)}</td>
 <td>${rateCell(pct(r.estimate,r.base))}<small>${fmt(r.estimate)}</small></td>
 <td>${isDone(r)?rateCell(pct(r.actual,r.base))+'<small>'+fmt(r.actual)+'</small>':'—'}</td>
 <td><span class="outcome ${isDone(r)?r.hit?'right':'wrong':'sub'}">${isDone(r)?icon(r.hit?'tick':'close',13):''}${status(r)}</span></td></tr>`).join('')}</tbody></table>`:`<div class="empty">${day.n?'该日已核验的预测全部命中。':'还没有已核验的结果。'}</div>`;
}
async function showFromDaily(id,d){
 const token=requestId;
 try{
   const doc=await book(d);
   if(section!=='daily'||token!==requestId)return;
   const stock=hydrate(doc).find(p=>p.id===id);
   if(!stock)throw Error();
   showStock(stock);
 }catch{if(section==='daily'&&token===requestId)toast('本期预测明细暂时不可用，请刷新重试。')}
}

function timeAware(a){
 return {...a,rows:a.rows.map(r=>{
   if(r.status==='pending'&&clock[r.market]>=r.target+(r.market==='A'?' 15:35':' 16:35'))return {...r,status:'late'};
   return r;
 })};
}

let lastRead=0;
function syncWhenVisible(){
 if(!document.hidden&&!$('#detail').open&&!$('#refresh').disabled&&Date.now()-lastRead>=600000)refresh();
}
document.addEventListener('visibilitychange',syncWhenVisible);
setInterval(syncWhenVisible,600000);
wave();theme();route();refresh();
