"""Close-to-next-close research screen. Only aggregated issues are retained."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import json
import math
from pathlib import Path
from statistics import mean, median
from urllib.request import urlopen
from zoneinfo import ZoneInfo

POOL = dict(s.split(":") for s in "000063:中兴通讯 000977:浪潮信息 002049:紫光国微 002230:科大讯飞 002241:歌尔股份 002281:光迅科技 002371:北方华创 002415:海康威视 002463:沪电股份 002475:立讯精密 002916:深南电路 300033:同花顺 300059:东方财富 300124:汇川技术 300274:阳光电源 300308:中际旭创 300394:天孚通信 300476:胜宏科技 300502:新易盛 300750:宁德时代 600584:长电科技 601138:工业富联 603019:中科曙光 603986:兆易创新 688008:澜起科技 688012:中微公司 688041:海光信息 688111:金山办公 688256:寒武纪 688981:中芯国际".split())
TZ = ZoneInfo("Asia/Shanghai")
# SSE 2027 calendar. No further weekday closures in December 2026.
HOLIDAYS = [(101,103),(205,213),(403,405),(501,505),(609,609),(915,915),(1001,1007)]
LOG = Path("docs/tech.json")


def trading(d):
    if not date(2026, 12, 1) <= d < date(2028, 1, 1):
        raise ValueError("Review the SSE calendar before continuing")
    return d.weekday() < 5 and not any(a <= d.month*100+d.day <= b for a,b in HOLIDAYS)


def next_day(d):
    d += timedelta(days=1)
    while not trading(d):
        d += timedelta(days=1)
    return d


import re
from urllib.parse import urlencode

GROUPS = {
    '芯片与设备':'002049 002371 600584 603986 688008 688012 688041 688256 688981',
    '通信与光模块':'000063 002281 300308 300394 300502',
    '金融科技':'300033 300059',
    '软件与智能应用':'002230 002415 688111',
    '服务器与算力':'000977 601138 603019',
    '印制电路板':'002463 002916 300476',
    '消费电子':'002241 002475',
    '电力与自动化':'300124 300274 300750',
}
GROUP = {code: g for g, codes in GROUPS.items() for code in codes.split()}

def valid(row):
    _, p, high, low, vol = row
    return all(math.isfinite(v) for v in row[1:]) and 0 < low <= p <= high and vol > 0


def rank(code, rows, d):
    if len(rows) < 21 or rows[0][0] != d or not all(map(valid, rows[:21])):
        return None
    if any(a[0]<=b[0] for a,b in zip(rows,rows[1:21])):
        return None
    _, p, high, low, vol = rows[0]
    if high == low:
        return None
    close = [r[1] for r in rows[:21]]
    ret = p/close[1]-1
    if abs(ret) > (0.201 if code.startswith(("300","688")) else 0.101):
        return None
    pos = (p-low)/(high-low)
    volume = vol/mean(r[4] for r in rows[1:6])
    gap = p/mean(close[:5])-1
    clip = lambda x: min(1,max(0,x))
    score = 35*pos + 25*clip(0.5+ret/0.08) + 20*clip(volume/1.3) + 20*clip(0.5+gap/0.10)
    move = median(abs(a/b-1) for a,b in zip(close,close[1:]))
    price = round(p*(1+max(-0.015,min(0.015, move*(score-50)/50))),2)
    return dict(code=code,name=POOL[code],close=p,price=price,pct=round((price/p-1)*100,2),
                score=round(score,2),change=round(100*ret,2),position=round(pos*100,1),
                volume=round(volume,2),gap=round(gap*100,2))


INDICES = ('sh000300', 'sz399006')
METHOD = 'direction-v3'
# Signs reflect the headline only. Unclear and administrative notices remain neutral.
BEAR = r'减持计划(?!.*(完成|届满|终止))|拟减持|立案调查|行政处罚决定|业绩预减|业绩预亏|风险提示|重大诉讼'
BULL = r'业绩预增|扭亏为盈|中标(?!.*风险)|签订.*重大合同|增持股份计划(?!.*终止)|以集中竞价交易方式回购股份的进展'


def announcements(d, items):
    end = datetime.combine(d, datetime.min.time()) + timedelta(hours=16,minutes=30)
    titles = [s for t,s in items if end-timedelta(days=3)<t<=end]
    if any(re.search(BEAR,s) for s in titles):
        return -1
    return int(any(re.search(BULL,s) for s in titles))


def features(d, quotes, funds, notices):
    # Ordered daily OHLCV, newest first. Never inspect the following day.
    bars = {c:[r[:5] for r in rows if r[0]<=d][:21] for c,rows in quotes.items()}
    cal = [r[0] for r in bars[INDICES[0]]]
    if len(cal)!=21 or cal[0]!=d or any([r[0] for r in bars[i]]!=cal for i in INDICES):
        raise ValueError('Index calendar incomplete')
    def ret(c,t):
        return bars[c][0][1]/bars[c][t][1]-1
    data = {}
    for c in POOL:
        a = bars.get(c,[])
        p = rank(c,a,d)
        if not p or [r[0] for r in a]!=cal or c not in notices:
            continue
        m = [funds.get(c,{}).get(t) for t in cal[:3]]
        if not all(m) or not all(math.isfinite(z) for row in m for z in row[:4]):
            continue
        # The money-flow feed may end before closing auction. Use only its flows.
        daily = [x[1]/y[1]-1 for x,y in zip(a,a[1:])]
        data[c] = dict(p, group=GROUP[c], flow=round(m[0][1]*100,3),
                       flow3=round(100*mean(x[1] for x in m),3),
                       net=round(m[0][0]/1e8,3), event=announcements(d,notices[c]),
                       impulse=0.5*m[0][1]+0.3*mean(x[1] for x in m)+0.2*m[0][3],
                       downside=mean(min(0,r)**2 for r in daily)**0.5,
                       reversal=-ret(c,3), 
                       rot=ret(c,3)-(a[3][1]/a[6][1]-1))
    if len(data)<25:
        raise ValueError('Fewer than 25 complete constituents')
    breadth = sum(ret(c,1)>0 for c in data)
    idx = [round(ret(c,t)*100,3) for c in INDICES for t in (1,5)]
    risk = (sum(x<0 for x in idx)>=3 or breadth/len(data)<0.4)
    # Rotation is acceleration over two 3-session blocks, excluding the stock itself.
    avg = mean(p['rot'] for p in data.values())
    for c,p in data.items():
        peers = [x['rot'] for k,x in data.items() if k!=c and p['group']==x['group']]
        p['rotation'] = round(100*(mean(peers)-avg),3) if peers else 0
    for key in ('score','impulse','downside','reversal','rotation'):
        vals = [p[key] for p in data.values()]
        for p in data.values():
            p['z'+key] = sum((x<p[key])-(x>p[key]) for x in vals)/(len(vals)-1)
    return dict(asof=str(d),valid=len(data),up=breadth,indices=idx,weak=risk),data


def select(snapshot, weights, omit=()):
    info, data = snapshot
    trend, rev, market, sector, capital, notice = weights
    def value(p):
        return (trend*p['zscore'] + rev*p['zreversal']
                + (0 if 'market' in omit else market*(-1 if info['weak'] else 0.35)*p['zdownside'])
                + (0 if 'sector' in omit else sector*p['zrotation'])
                + (0 if 'flow' in omit else capital*p['zimpulse'])
                + (0 if 'news' in omit else notice*p['event']))
    order = sorted(data,key=lambda c:(-value(data[c]),c))
    return [(c,value(data[c])) for c in order[:5]]
def confirm(d,quotes):
    """Cross-check current, unadjusted closes against dated Tencent snapshots."""
    url = 'https://qt.gtimg.cn/q='+','.join(symbol(c) for c in POOL)
    with urlopen(url,timeout=16) as response:
        lines = response.read(500000).decode('gb18030',errors='replace').split(';')
    matched = {idx:quotes[idx] for idx in INDICES}
    for line in lines:
        fields = line.split('~')
        if len(fields)<=30 or fields[2] not in POOL:
            continue
        c = fields[2]
        try:
            stamp = datetime.strptime(fields[30],'%Y%m%d%H%M%S')
            close = float(fields[3])
        except ValueError:
            continue
        if (stamp.date()==d and stamp.hour>=15 and quotes.get(c) and
                quotes[c][0][0]==d and close==quotes[c][0][1]):
            matched[c] = quotes[c]
    if len(matched)-len(INDICES)<25:
        raise ValueError('Insufficient matched Sina/Tencent closes')
    return matched


WEIGHTS = (6,0,2,2,3,3)
REVISION = '2026-12-28'


def symbol(code):
    return code if code in INDICES else ('sh' if code.startswith('6') else 'sz') + code


def read(url, timeout=14, **kwargs):
    with urlopen(url+'?'+urlencode(kwargs), timeout=timeout) as response:
        return response.read(2000000)


def sina(service, **params):
    endpoints = ['https://'+host+'/quotes_service/api/json_v2.php/'+service
                 for host in ('vip.stock.finance.sina.com.cn','money.finance.sina.com.cn')]
    if service=='CN_MarketData.getKLineData':
        endpoints.append('https://quotes.sina.cn/cn/api/jsonp_v2.php/var%20data=/CN_MarketDataService.getKLineData')
    for url in endpoints:
        try:
            raw = read(url,timeout=8,**params)
            if b'([' in raw and b'])' in raw:
                raw = raw[raw.index(b'([')+1:raw.rindex(b'])')+1]
            items = json.loads(raw)
            if isinstance(items,list) and items:
                return items
        except (OSError,ValueError) as exc:
            print(service,url.split('/')[2],type(exc).__name__,flush=True)
    raise ValueError('No valid Sina response for '+service)


def prices(c, n=34):
    try:
        items = sina('CN_MarketData.getKLineData',symbol=symbol(c),scale=240,ma='no',datalen=n)
        return [(date.fromisoformat(x['day']), *[float(x[k]) for k in ('close','high','low','volume')])
                for x in reversed(items)]
    except (ValueError,TypeError,KeyError) as exc:
        print('Missing bars',c,type(exc).__name__,flush=True)
        return []


def flows(c, n=5):
    items = sina('MoneyFlow.ssl_qsfx_zjlrqs',page=1,num=n,sort='opendate',asc=0,daima=symbol(c))
    keys = ('netamount','ratioamount','trade','r0_ratio','cate_ra')
    return {date.fromisoformat(x['opendate']):tuple(float(x[k]) for k in keys)
            for x in items if all(x.get(k) not in ('',None,'-') for k in keys)}


def disclosures(c, start, end):
    hits = {}
    for page in range(1,7):
        raw = read('https://np-anotice-stock.eastmoney.com/api/security/ann',sr=-1,page_size=100,
                   page_index=page,ann_type='A',stock_list=c,begin_time=start,end_time=end)
        doc = json.loads(raw)['data']
        for item in doc['list']:
            stamp = item.get('display_time')
            if stamp and any(x['stock_code']==c for x in item.get('codes',[])):
                hits[item['art_code']] = (datetime.fromisoformat(stamp[:19]),item['title_ch'])
        if page*100>=int(doc['total_hits']):
            return sorted(hits.values())
    raise ValueError('Incomplete disclosure feed')


def load_data(d, replay=False):
    start = date(2026,6,1) if replay else d-timedelta(days=5)
    n = max(212,(datetime.now(TZ).date()-start).days+4) if replay else 34
    work = [(prices,(c,n)) for c in (*POOL,*INDICES)]
    work.extend((flows,(c,n if replay else 5)) for c in POOL)
    work.extend((disclosures,(c,start,d+timedelta(days=1))) for c in POOL)
    def get(job):
        f,args = job
        for i in range(2):
            try:
                return f(*args)
            except Exception as e:
                if i:
                    print(f.__name__,args[0],type(e).__name__)
        return None
    out = {prices:{}, flows:{}, disclosures:{}}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for (f,args),data in zip(work,pool.map(get,work)):
            if data is not None:
                out[f][args[0]] = data
    return out[prices],out[flows],out[disclosures]


def issue(d,quotes,funds=None,notices=None):
    if funds is None:
        # Compatibility with the existing Actions preflight. Do not publish this check.
        n = sum(bool(rank(c,quotes.get(c,[]),d)) for c in POOL)
        if n<25:
            raise ValueError('Insufficient daily closes')
        return dict(valid=n,target=str(next_day(d)))
    state = features(d,quotes,funds,notices)
    info,data = state
    picks = []
    for c,score in select(state,WEIGHTS):
        p = data[c]
        fields = ('code','name','close','price','pct','score','change','position','volume','gap',
                  'group','flow','flow3','net','rotation','event')
        picks.append(dict({k:p[k] for k in fields}, direction='up',directionScore=round(score,4)))
    return dict(info,method=METHOD,target=str(next_day(d)),picks=picks,cutoff='16:30+08:00')


def pending(log,d):
    if not log or log[-1]['asof']<str(d):
        return True
    old = log[-1]
    return (old['asof']==str(d)==REVISION and old.get('method')=='v2-quarter'
            and old['target']==str(next_day(d)) and 'direction' not in old)


def update(log,d,quotes,funds,notices):
    if not pending(log,d):
        return False
    new = issue(d,quotes,funds,notices)
    if log and log[-1]['asof']==str(d):
        # One date, separately named revision. Keep all original fields including the five picks.
        log[-1]['direction'] = new
        return True
    for prev in log[-20:]:
        due = prev['target']
        if due>str(d):
            continue
        primary = prev['picks']
        names = primary + prev.get('direction',{}).get('picks',[])
        saved = next((x for period in reversed(log) for x in period.get('results',[]) if x['date']==due),{})
        known = dict(saved.get('byCode',{}))
        known.update({p['code']:v for p,v in zip(primary,saved.get('actual',[])) if v})
        if all(known.get(p['code']) for p in names):
            continue
        for p in names:
            c = p['code']
            if not known.get(c):
                known[c] = next((r[1] for r in quotes.get(c,[]) if str(r[0])==due and valid(r[:5])),None)
        new.setdefault('results',[]).append(dict(date=due,actual=[known[x['code']] for x in primary],byCode=known))
    log.append(new)
    return True

# python3 next_day.py --replay: in-memory research only, no ledger writes.
def replay(quotes, funds, notices):
    dates = sorted(x[0] for x in quotes[INDICES[0]] if date(2026,6,8)<=x[0]<=date(2026,12,25))
    if len(dates)!=138 or len(notices)!=30:
        raise ValueError('Incomplete replay data. Do not silently change the window.')
    by_code = {c:{r[0]:r[1] for r in quotes[c] if valid(r[:5])} for c in POOL}
    snapshots = [(features(d,quotes,funds,notices),t) for d,t in zip(dates,dates[1:])]
    dev,test = snapshots[:92],snapshots[92:]
    def stats(weeks, w, omit=()):
        counts = []
        for state,t in weeks:
            data = state[1]
            names = [c for c,v in select(state,w,omit)] if w else data
            outcomes = [int(by_code[c][t]>data[c]['close']) for c in names if t in by_code[c]]
            counts.append((sum(outcomes),len(outcomes)))
        return [sum(h for h,n in counts),sum(n for h,n in counts),sum(h>=4 for h,n in counts if n==5)]

    variants = {
     'original':(1,0,0,0,0,0),
     'confirm':(4,0,2,2,3,3),
     'rotate':(2,1,2,4,2,3),
     'defend':(1,1,4,2,2,3),
     'dip':(1,4,2,2,3,3),
     'revert':(1,3,2,-2,2,3),
     'crowding':(3,1,2,2,-2,3),
     'exhaust':(1,3,2,-2,-2,3),
    }
    phase2={'balanced':(6,0,2,2,3,3),'light':(8,0,1,1,2,3),'flow':(6,0,1,1,4,3),'breadth':(6,0,3,1,2,3),'leaders':(6,0,1,3,1,3)}
    variants.update(phase2)
    for name,w in variants.items():
        print('development',name,stats(dev,w),[stats(dev[i*92//3:(i+1)*92//3],w) for i in range(3)])
    for name,w in [('price-volume',variants['original']),('pool',None),('direction',WEIGHTS)]:
        print('historical check',name,stats(test,w))
    for f in ('market','sector','flow','news'):
        print('remove',f,stats(test,WEIGHTS,[f]))


if __name__ == '__main__':
    import sys
    now = datetime.now(TZ)
    today = now.date()
    if sys.argv[1:]==['--replay']:
        replay(*load_data(date(2026,12,28),True))
    elif sys.argv[1:]:
        raise SystemExit('Expected --replay or no arguments')
    elif (now.hour,now.minute)<(16,30) or not trading(today):
        print('No publication before the cutoff or on a market holiday')
    else:
        log = json.loads(LOG.read_text(encoding='utf-8'))
        if pending(log,today):
            quotes,funds,notices = load_data(today)
            inputs = (confirm(today,quotes),funds,notices)
            if datetime.now(TZ).date()!=today:
                raise RuntimeError('Day changed')
            if update(log,today,*inputs):
                LOG.write_text(json.dumps(log,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
                print('Recorded',today,log[-1]['target'])
        else:
            print('Already recorded',today)
