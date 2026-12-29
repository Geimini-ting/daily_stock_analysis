"""Build public, replayable forecast results. Never writes a forecast."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo
import json, math, re
from screen import UNIVERSE, symbol, backup, get

DOCS = Path(__file__).resolve().parent / 'docs'
FIRST = '2026-12-29'
ZONES = {'A':'Asia/Shanghai','HK':'Asia/Hong_Kong','US':'America/New_York'}
H = (1,3,15)
SYMS = {(m,c.split('.')[0]):symbol(m,c) for m,g in UNIVERSE.items()
        for codes in g.values() for c in codes.split()}

def check(ok, message):
    if not ok:
        raise ValueError(message)

def price(x):
    return type(x) in (int,float) and math.isfinite(x) and x > 0

def finished(m,d,now):
    local = now.astimezone(ZoneInfo(ZONES[m]))
    # Wait for the full close even on half days and allow time for publication.
    return (local.date(),local.hour,local.minute) >= (date.fromisoformat(d),15 if m=='A' else 16,35)

def validate(obj):
    d = obj['date']
    day = date.fromisoformat(d)
    seed = d == FIRST
    check(day.isoweekday()<=5 and d>=FIRST and day.isoformat()==d,'date')
    stamp = datetime.fromisoformat(obj['quoteCutoff'])
    check(stamp.tzinfo and stamp.astimezone(ZoneInfo(ZONES['A'])).date()==day,'cutoff')
    markets = obj['markets']
    check(0<len(markets)==len({x['market'] for x in markets})<=3,'markets')
    for x in markets:
        m = x['market']
        check(m in ZONES and x['title'] and x['view'] and x['news'].startswith('https://'), 'market evidence')
        check(len(x['picks'])==len({p['code'] for p in x['picks']})==5,m+' count')
        if not seed:
            start = date.fromisoformat(x['asof'])
            dates = x['sessions']
            check((start<day and dates[0]==d) if m=='US' else start==day,'base session')
            check(len(dates)==15 and sorted(set(dates))==dates and
                  all(start<date.fromisoformat(z)<=start+timedelta(days=45)
                      and date.fromisoformat(z).weekday()<5 for z in dates),'calendar')
            local = stamp.astimezone(ZoneInfo(ZONES[m]))
            check((local.date(),local.hour,local.minute)<(date.fromisoformat(dates[0]),9,30),'late forecast')
            check(finished(m,x['asof'],stamp),'base not closed')
            check(x['version'] and x['review'] and x['skip'] and len(set(x['candidates']))>=7,'review')
        for p in x['picks']:
            c = p['code']
            check(price(p['base']) and p['name'] and p['sector'] and p['risk'] and p['analysis']
                  and all(p[k].startswith('https://') for k in ['history','source']),str(c)+' evidence')
            if not seed:
                check(c in x['candidates'] and (m,c) in SYMS and
                      math.isfinite(p['d5']) and p['sourceDate']<=d, 'candidate '+str(c))
                date.fromisoformat(p['sourceDate'])
            check([t['sessions'] for t in p['targets']]==list(H),'horizons')
            for t in p['targets']:
                check(price(t['price']) and (seed or t['date']==dates[t['sessions']-1]), 'target')
                if 'changePct' in t:
                    check(abs(100*(t['price']/p['base']-1)-t['changePct'])<.0051,'return')

def histories(key):
    m,c = key
    s = SYMS.get(key)
    feeds = []
    for provider in ('Tencent','Stock Analysis'):
        try:
            if provider=='Tencent':
                url = 'https://web.ifzq.gtimg.cn/appstock/app/kline/kline?param='+s+',day,,,180,'
                rows = json.loads(get(url))['data'][s]['day']
            else:
                rows = backup(m,c)
            feeds.append({r[0]:float(r[2]) for r in rows if len(r)>=6 and
                          float(r[5])>0 and price(float(r[2]))})
        except Exception as exc:
            print(m,c,provider,type(exc).__name__)
            feeds.append({})
    return feeds

def quote(feeds,day):
    a,b = (feed.get(day) for feed in feeds)
    if not (price(a) and price(b)):
        return None,'missing'
    if abs(a-b)>.0051:
        return None,'conflict'
    return a,'verified'

def sign(n):
    return (n>0)-(n<0)

def metrics(rows):
    done = [r for r in rows if 'actual' in r]
    n = len(done)
    hits = sum(r['hit'] for r in done)
    up = sum(r['actual']>r['base'] for r in done)
    return dict(n=n,hits=hits,accuracy=round(100*hits/n,2) if n else None,
                up=up,mae=round(sum(abs(r['actual']-r['estimate'])/r['base']*100 for r in done)/n,3) if n else None,
                pending=sum(r['status']=='pending' for r in rows),
                missing=len(rows)-n-sum(r['status']=='pending' for r in rows))

def score(books,old,now,fetch=histories,legacy=()):
    rows = []
    needs = set()
    seen = set()
    for obj in books:
        validate(obj)
        d = obj['date']
        for x in obj['markets']:
            m = x['market']
            group = 'snapshot' if d==FIRST else 'regular'
            key = (group,m,x.get('asof',d))
            check(key not in seen,'duplicate market base')
            seen.add(key)
            for p in x['picks']:
                for t in p['targets']:
                    rows.append(dict(issue=d,market=m,code=p['code'],name=p['name'],group=group,
                                     version=x.get('version','snapshot'),base=p['base'],asof=x.get('asof',d),
                                     horizon=t['sessions'],target=t['date'],estimate=t['price'],d5=p.get('d5')))
    for x in legacy:
        for p in x['picks']:
            rows.append(dict(issue=x['created'][:10],market=x['market'],code=p['code'],name=p['name'],
                             group='legacy',version=x['kind'],base=p['base'],asof=x['asof'],
                             horizon=1,target=x['target'],estimate=p['estimate'],d5=None))
    verified = dict(old.get('verified',{}))
    adjustments = set(old.get('adjustments',[]))
    for r in rows:
        m,c,t = r['market'],r['code'],r['target']
        k = '/'.join([m,c,t])
        if finished(m,t,now) and k not in verified:
            needs.add((m,c))
    with ThreadPoolExecutor(4) as pool:
        feeds = dict(zip(sorted(needs),pool.map(fetch,sorted(needs))))
    for r in rows:
        m,c,t = r['market'],r['code'],r['target']
        k = '/'.join([m,c,t])
        r['status'] = 'pending'
        if not finished(m,t,now):
            continue
        if k not in verified:
            a,status = quote(feeds[m,c],t)
            if a is None:
                r['status']=status
                continue
            verified[k]=dict(close=a,checked=now.isoformat(timespec='minutes'))
        a,b,e = verified[k]['close'],r['base'],r['estimate']
        ref_key = k+'/'+r['asof']
        if r['group']=='regular' and k not in old.get('verified',{}):
            # A split can retrospectively change both feeds' historical prices.
            ref = [f.get(r['asof']) for f in feeds[m,c]]
            if any(v and abs(v-b)>.0051 for v in ref):
                adjustments.add(ref_key)
        if ref_key in adjustments or abs(a/b-1)>.45:
            r['status']='adjustment'
            continue
        r.update(status='verified',actual=a,actualPct=round((a/b-1)*100,4),
                 hit=sign(a-b)==sign(e-b))
    summary = []
    for group in ('regular','snapshot'):
        for m in ZONES:
            for h in H:
                subset=[r for r in rows if (r['group'],r['market'],r['horizon'])==(group,m,h)]
                days=sorted({r['target'] for r in subset if 'actual' in r})
                recent=[r for r in subset if r['target'] in days[-20:]]
                item=dict(group=group,market=m,horizon=h,**metrics(subset),recent=metrics(recent))
                if group=='regular':
                    # Audit an alternative on the same dates. Never replace recorded forecasts.
                    hot=[r for r in recent if r['d5']>8 and r['estimate']>r['base'] and 'actual' in r]
                    item['heatTest']=dict(n=len(hot),dates=len(set(r['target'] for r in hot)),
                        original=sum(r['hit'] for r in hot),reverse=sum(r['actual']<r['base'] for r in hot))
                    item['versions']={v:metrics([r for r in subset if r['version']==v])
                                      for v in sorted(set(r['version'] for r in subset))}
                summary.append(item)
    return dict(issues=[b['date'] for b in books],rows=rows,summary=summary,verified=verified,adjustments=sorted(adjustments))

def main():
    now = datetime.now(ZoneInfo(ZONES['A']))
    out = DOCS/'scoreboard.json'
    old = json.loads(out.read_text()) if out.exists() else {}
    hashes,books = {},[]
    for f in sorted(DOCS.glob('forecast-????-??-??.json')):
        obj = json.loads(f.read_text())
        check(f.name=='forecast-'+obj['date']+'.json' and obj['date']<=str(now.date()),'issue file')
        hashes[f.name]=sha256(f.read_bytes()).hexdigest()
        books.append(obj)
    check(books and all(hashes.get(k)==v for k,v in old.get('hashes',{}).items()),'published issue changed')
    result = score(books,old,now,legacy=json.loads((DOCS/'research.json').read_text()))
    result['hashes']=hashes
    result['checkedDate']=str(now.date())
    if {k:v for k,v in old.items() if k!='updated'}!=result:
        result['updated']=now.isoformat(timespec='minutes')
        out.write_text(json.dumps(result,ensure_ascii=False,indent=1,allow_nan=False)+'\n')
    print('Issues',len(books),'rows',len(result['rows']),'verified quotes',len(result['verified']))
    for r in result['rows']:
        if r['status'] not in ('pending','verified'):
            print('::warning::',r['market'],r['code'],r['target'],r['status'])

if __name__=='__main__':
    main()
