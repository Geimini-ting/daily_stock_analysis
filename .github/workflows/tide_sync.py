"""GitHub-hosted daily research. No local jobs, brokerage or private account data."""
from datetime import datetime, date, timedelta
from pathlib import Path
from collections import defaultdict
from zoneinfo import ZoneInfo
import json
import math
import os
import re
import sys
from copy import deepcopy

from tide_account import replay
from tide_research import research
from tide_feed import fetch
from tide_model import universe, select

HERE = Path(__file__).resolve().parent
BEIJING = ZoneInfo('Asia/Shanghai')
NY = ZoneInfo('America/New_York')
MARKETS = ('A','HK','US')
TERMS = (1,3,15)
START = date(2026,12,28)
# SSE holiday notice 2026-12-23, SEHK CT/077/26, NYSE holidays 2027.
HOLIDAYS = {
    'A':'0101 0205 0208 0209 0210 0211 0212 0405 0503 0504 0505 0609 0915 1001 1004 1005 1006 1007',
    'HK':'0101 0208 0209 0326 0329 0405 0513 0609 0701 0916 1001 1008 1227',
    'US':'0101 0118 0215 0326 0531 0618 0705 0906 1125 1224'
}

def calendar(now):
    if now.tzinfo is None:
        raise ValueError("timezone required")
    now = now.astimezone(BEIJING)
    end = max(now.date()+timedelta(days=65), date(2027,2,1))
    days = [START+timedelta(days=i) for i in range((min(end,date(2027,12,31))-START).days+1)]
    sessions = {m:[d.isoformat() for d in days if d.weekday()<5 and
                   (d.year!=2027 or d.strftime('%m%d') not in HOLIDAYS[m].split())] for m in MARKETS}
    if end.year>2027:
        import pandas_market_calendars as mc
        for m,c in zip(MARKETS,('SSE','HKEX','NYSE')):
            extra = mc.get_calendar(c).valid_days('2028-01-01',end.isoformat())
            sessions[m].extend(t.date().isoformat() for t in extra)
    # Conservative on early closes. Never take a still-forming daily bar.
    limits = {}
    for m,hm in zip(MARKETS,((15,15),(16,25),(16,20))):
        local = now.astimezone(NY if m=='US' else BEIJING)
        cutoff = local.date()-timedelta(days=int((local.hour,local.minute)<hm))
        limits[m] = max(day for day in sessions[m] if day<=cutoff.isoformat())
    return sessions,limits

def targets(sessions, base):
    i = sessions.index(base)
    return [sessions[i+t] for t in TERMS]

def read(path, default=None):
    return json.loads(path.read_text(encoding='utf8')) if path.exists() else default

def encode(x):
    return json.dumps(x, ensure_ascii=False,allow_nan=False,separators=(',',':'))

def save(path, obj, immutable=False):
    path.parent.mkdir(parents=True,exist_ok=True)
    if immutable and path.exists():
        if read(path)!=obj:
            raise ValueError('refuse to rewrite an issued forecast')
        return
    path.write_text(encode(obj)+'\n',encoding='utf8')

def good(v):
    return type(v) in (int,float) and math.isfinite(v) and v>0

def valid(rows, m):
    return len(rows)==10 and len({r['code'] for r in rows})==10 and all(
        r['m']==m and good(r['base']) and len(r['targets'])==3 and
        all(good(v) for v in r['targets']) for r in rows)

def issue(seed, m):
    return dict(issue=seed['date'],cutoff=seed['cutoff'],m=m,model='T10-01',
        baseDate=seed['baseDate'][m], due=seed['due'][m],
        stocks=[s for s in seed['stocks'] if s['m']==m],
        prices={s['code']:seed['prices'].get(s['code'],[]) for s in seed['stocks'] if s['m']==m})

def window(m, now, base, sessions):
    """Daily edition in China, before the next opening bell. No backfilling."""
    today = now.date().isoformat()
    if (now.hour,now.minute)<(17,0):
        return False
    if m!='US':
        return today==base
    ny = now.astimezone(NY)
    return (today==ny.date().isoformat() and (ny.hour,ny.minute)<(9,15)
            and today==targets(sessions,base)[0])

def hit(base, estimate, actual):
    return (estimate>base)-(estimate<base)==(actual>base)-(actual<base)

def grade(issues, bars, asof, ledger):
    summary = {m:{str(t):[0,0] for t in TERMS} for m in MARKETS}
    days, pending = {}, defaultdict(lambda:defaultdict(int))
    overdue = 0
    for f in sorted(issues,key=lambda x:(x['issue'],x['m'])):
        dt,m = f['issue'],f['m']
        daily=days.setdefault(dt,{})
        daily[m]=[0,0]
        for s in f['stocks']:
            c=s['code']
            for j,t in enumerate(TERMS):
                target=f['due'][j]
                key='/'.join((dt,m,c,str(t)))
                if target<=asof[m] and key not in ledger:
                    quote=bars.get(c,{}).get(target,{})
                    if good(quote.get('close')):
                        actual=round(quote['close'],4)
                        if actual>0:
                            ledger[key]=dict(issue=dt,m=m,code=c,h=t,due=target,base=s['base'],
                                estimate=s['targets'][j],actual=actual,source=quote.get('source',''),
                                hit=hit(s['base'],s['targets'][j],actual))
                if key not in ledger:
                    pending[target][(m,t)]+=1
                    overdue+=int(target<=asof[m])
                    continue
                row=ledger[key]
                if ((row['issue'],row['m'],row['code'],row['h'])!=(dt,m,c,t)
                    or target>asof[m] or row['due']!=target or row['base']!=s['base']
                    or row['estimate']!=s['targets'][j] or not good(row['actual'])
                    or row['hit']!=hit(row['base'],row['estimate'],row['actual'])):
                    raise ValueError('settled outcome changed: '+key)
                for pair in [daily[m],summary[m][str(t)]]:
                    pair[0]+=int(row['hit'])
                    pair[1]+=1
    if len(ledger)!=sum(n for d in days.values() for _,n in d.values()):
        raise ValueError('missing or duplicated issue')
    upcoming={d:[[m,t,n] for (m,t),n in sorted(v.items())] for d,v in sorted(pending.items())}
    return dict(matrix=summary,days=days,calendar=upcoming,overdue=overdue,
                total=len(issues)*30,verified=len(ledger),correct=sum(int(r['hit']) for r in ledger.values()))

def sync(root, now, bars, fx, run, choose=select, *, company=False, company_closes=None):
    root = Path(root)
    now=now.astimezone(BEIJING)
    stamp=now.isoformat(timespec='seconds')
    today=stamp[:10]
    sessions,asof=calendar(now)
    seed=read(HERE/'tide_seed.json')
    if stamp<seed['cutoff']:
        raise ValueError('Cannot predate first publication')
    folder=root/'tide'
    archive=folder/'issues'
    docs=root/'docs'
    for m in MARKETS:
        first=issue(seed,m)
        save(archive/(first['issue']+'-'+m+'.json'),first,True)
    issues=[read(path) for path in sorted(archive.glob('*.json'))]
    if len({(f['m'],f['baseDate']) for f in issues})!=len(issues):
        raise ValueError('duplicate base date')
    latest={}
    for f in issues:
        m=f['m']
        if not valid(f['stocks'],m) or f['issue']>today or not f['baseDate']<=asof[m]:
            raise ValueError('invalid forecast history')
        latest[m]=f
    pool=universe(seed['stocks'])
    status={}
    problems=[]
    coverage={}
    for m in MARKETS:
        base=asof[m]
        coverage[m]=sum(base in bars.get(x['code'],{}) for x in pool if x['m']==m)
        status[m]='已发布' if latest[m]['issue']==today else '沿用上期'
        if coverage[m]<10:
            problems.append(m+' 有效收盘价不足 10 只')
        if company or latest[m]['baseDate']==base or not window(m,now,base,sessions[m]):
            continue
        if latest[m]['issue']>=today:
            raise ValueError('issue date conflict')
        try:
            rows=choose(m, pool, bars, base, stamp)
            if not valid(rows,m):
                raise ValueError('incomplete selection')
            for s in rows:
                close=bars[s['code']][base]['close']
                if abs(close-s['base'])>0.0051:
                    raise ValueError('base price mismatch')
            prices={s['code']:[round(row['close'],4) for d,row in sorted(bars[s['code']].items())
                    if d<=base][-21:] for s in rows}
            f=dict(issue=today,cutoff=stamp,m=m,baseDate=base,due=targets(sessions[m],base),
                   stocks=rows,prices=prices,model='T10-cloud-1')
            encode(f)
        except (ValueError, KeyError, TypeError, ArithmeticError) as ex:
            print(m,'selection paused:',type(ex).__name__,str(ex)[:100])
            status[m]='数据不足，沿用上期'
            problems.append(m+' 暂未发布')
            continue
        save(archive/(today+'-'+m+'.json'),f,True)
        latest[m]=f
        issues.append(f)
        status[m]='已发布'
    ledger=read(folder/'grades.json',{})
    totals=grade(issues,bars,asof,ledger)
    save(folder/'grades.json',ledger)
    save(folder/'accuracy.json',totals)
    p=replay(seed['portfolio'],bars,fx,sessions,asof,read(folder/'portfolio.json'))
    if p['pending']:
        problems.append('模拟账户等待补价')
    if totals['overdue']:
        problems.append(str(totals['overdue'])+' 项到期缺价')
    if p['cash']<0 or abs(p['net']-p['cash']-sum(x['value'] for x in p['positions']))>0.011:
        raise ValueError('account mismatch')
    save(folder/'portfolio.json',p)
    db={k:deepcopy(seed[k]) for k in ('id','legacy')}
    if company:
        closing = bars if company_closes is None else company_closes
        latest,status,detail,notices=research(root,now,closing,asof,sessions,pool,
                                              (read,save,grade,valid,targets))
        problems.extend(notices)
        for m in MARKETS:
            if latest[m]["issue"] == today:
                continue
            if today not in sessions[m]:
                status[m] = "休市"
            elif (now.hour, now.minute) < (20, 40):
                status[m] = "待发布"
            else:
                status[m] = "未更新"
                problems.append(m+" 当日研判未发布")
        db.update(id="F10-01",scoreVersion="T10-01",research=detail)
        if detail["public"]["overdue"]:
            problems.append(str(detail["public"]["overdue"])+" 项公司研判等待双源核价")
        if p["settledThrough"]=="2026-12-30" and today>="2026-12-31":
            # Asia only. Never book this mark or merge it with US positions.
            db["asiaEstimate"]=dict(date="2026-12-31",a=76.70,hk=385.08,fx=0.85417)
    # The original one-day cohort is intentionally separate from all T10 data.
    for m in MARKETS:
        rows=[x for x in read(docs/'scoreboard.json',{}).get('rows',[])
              if x['group']=='legacy' and x['market']==m and x['issue']==seed['date']
              and x['horizon']==1 and x['status']=='verified' and good(x.get('actual'))]
        if len(rows)==5 and len({x['code'] for x in rows})==5:
            db['legacy'][m]=[sum(hit(x['base'],x['estimate'],x['actual']) for x in rows),5,0]
    db.update(schema=2,run=run,cutoff=stamp,date=max(z['issue'] for z in latest.values()),
              baseDate={m:f['baseDate'] for m,f in latest.items()},
              due={m:f['due'] for m,f in latest.items()},issued={m:f['issue'] for m,f in latest.items()},
              status=status,prices={},stocks=[],portfolio=p,score=totals,alerts=problems,coverage=coverage)
    for m in MARKETS:
        db['prices'].update(latest[m]['prices'])
        for s in latest[m]['stocks']:
            db['stocks'].append({k:s[k] for k in ('m','code','name','base','targets','sector')})
    if len(db['stocks'])!=30 or len({s['code'] for s in db['stocks']})!=30:
        raise ValueError('incomplete dashboard')
    save(docs/'tide-live.json',db)
    template=(HERE/'tide_template.html').read_text(encoding='utf8')
    if template.count('%%DATA%%')!=1:
        raise ValueError('template data slot')
    html=template.replace('%%DATA%%',encode(db).replace('<',r'\u003c'))
    for name in ['index.html','next.html']:
        (docs/name).write_text(html,encoding='utf8')
    print('Tide run',run,stamp,'closed',asof,'coverage',coverage,'published',db['issued'])
    print('Graded',totals['correct'],'/',totals['verified'],'of',totals['total'],
          'paper equity',p['net'],'as of',p['settledThrough'],'closed',p['closed'])
    for problem in problems:
        print('::warning::'+problem)
    return db

def main():
    now=datetime.now(BEIJING)
    seed=read(HERE/'tide_seed.json')
    _,bounds=calendar(now)
    pool=universe(seed['stocks'])
    # If the session changes during network I/O, discard that snapshot and retry once.
    for _ in range(2):
        company_closes = {}
        bars,fx=fetch(pool,bounds,company_closes=company_closes)
        at=datetime.now(BEIJING)
        fresh_bounds = calendar(at)[1]
        if fresh_bounds == bounds:
            break
        bounds = fresh_bounds
    else:
        raise RuntimeError('Trading session changed twice during quote retrieval')
    run=os.environ['GITHUB_RUN_ID']+'-'+os.environ['GITHUB_RUN_ATTEMPT']
    db=sync(Path.cwd(),at,bars,fx,run,company=True,company_closes=company_closes)
    score=db['research']['public']
    lines=['## 潮汐研究室 · '+db['cutoff'], '',
           ' | '.join(m+': '+db['issued'][m]+' (10)' for m in MARKETS),
           '',f"公司研判已核验 {score['verified']} / {score['total']}，命中 {score['correct']}，待补价 {score['overdue']}",
           '',f"模拟净值 ¥{db['portfolio']['net']:,.2f}",'','、'.join(db['alerts'])]
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as out:
        out.write('\n'.join(lines)+'\n')
    if db['alerts']:
        with open(os.environ['GITHUB_OUTPUT'],'a') as out:
            print('incomplete=yes',file=out)

if __name__=='__main__':
    main()
