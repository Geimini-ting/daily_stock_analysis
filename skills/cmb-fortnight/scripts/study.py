"""Read existing 600036 closes. No HTTP, brokerage, model API or training."""
from argparse import ArgumentParser
from bisect import bisect_left
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from statistics import mean, stdev
import csv
import json
import sqlite3

ROOT = Path(__file__).resolve().parents[3]
LOCK = '3f013ef19a8c335f67e583c21d3e44665ec714ed47899f68d8d368547aaf92e7'
DAY = timedelta(days=1)
TZ = timezone(timedelta(hours=8))


def read_prices(path, db=None, asof=None):
    prices = {}

    def add(day, value):
        d = date.fromisoformat(day)
        if asof and d > asof:
            return
        v = Decimal(str(value))
        if not v.is_finite() or v <= 0 or d.weekday() > 4:
            raise ValueError('Bad close or date: ' + day)
        if d in prices and prices[d] != v:
            raise ValueError('Conflicting prices: ' + day)
        prices[d] = v

    with path.open(encoding='utf-8-sig', newline='') as f:
        for row in csv.reader(f):
            if not row:
                continue
            if row[0].lower() == 'date' and not prices:
                if row[2].lower() != 'close':
                    raise ValueError('Expected date,open,close,high,low')
                continue
            d = date.fromisoformat(row[0])
            if asof and d > asof:
                continue
            o, c, h, low = map(Decimal, row[1:5])
            if not (0 < low <= min(c, o) <= max(c, o) <= h):
                raise ValueError('Invalid price range: ' + row[0])
            add(row[0], c)
    if db:
        db = db.resolve(strict=True)
        for suffix in ('-wal', '-journal'):
            side = Path(str(db) + suffix)
            if side.is_symlink() or (side.exists() and side.stat().st_size):
                raise ValueError('Need a quiescent database')
        conn = sqlite3.connect(db.as_uri() + '?mode=ro&immutable=1', uri=True)
        try:
            sql = 'SELECT day,data FROM daily_prices WHERE code=? AND day<=? ORDER BY day'
            for day, data in conn.execute(sql, ('600036', (asof or date.max).isoformat())):
                r = json.loads(data)
                if day != r['day']:
                    raise ValueError('Database date mismatch')
                add(day, r['close'])
        finally:
            conn.close()
    return dict(sorted(prices.items()))


def snapshot_hash(p):
    return sha256(''.join(f'{d},{v.normalize()}\n' for d, v in sorted(p.items())).encode()).hexdigest()


def policy():
    raw = (ROOT / 'records/commitment.json').read_bytes()
    if sha256(raw).hexdigest() != LOCK:
        raise ValueError('Original commitment changed')
    return json.loads(raw)


def change(a, b):
    return (float(b) / float(a) - 1) * 100


def metrics(series):
    if len(series) < 61:
        raise ValueError('Need 61 closes')
    x = [float(v) for v in series[-61:]]
    last = x[-1]
    win = x[-20:]
    r = [change(x[i-1], x[i]) for i in range(-20, 0)]
    rank = 50 if max(win) == min(win) else 100*(last-min(win))/(max(win)-min(win))
    return [round(a, 1) for a in (change(x[-6], last), change(x[-21], last),
            change(x[0], last), change(mean(win), last), rank, stdev(r))]


def anchors(ds, first, count):
    def lookup(target):
        j = bisect_left(ds, target)
        if j < len(ds) and ds[j] <= target + 7*DAY:
            return j
        return None
    return [lookup(first+i*14*DAY) for i in range(count+1)]


def cases(p):
    rules = policy()['backtest']
    ds, values = list(p), list(p.values())
    first = date.fromisoformat(rules['first'])
    ids = anchors(ds, first, rules['count'])
    order = sorted(range(rules['count']), key=lambda i: sha256(f'CMB-v1:{i}'.encode()).digest())
    for i in order:
        a = ids[i]
        features = None if a is None or a < 60 else metrics(values[:a+1])
        yield i, a, ids[i+1], features


def masked(p):
    return ['%02d '%k + (' '.join(map(str, f)) if f else 'NA')
            for k, (_, _, _, f) in enumerate(cases(p), 1)]


def describe(p, origin):
    ds, values = list(p), list(p.values())
    f = metrics(values)
    # Nearest 30 periods on a fixed, pre-2022, two-week grid. No outcome in distance.
    ix = anchors(ds, date(2013, 1, 2), 235)
    matches = []
    for a, b in zip(ix, ix[1:]):
        if a is None or b is None or a < 60 or ds[b].year >= 2022 or ds[b] >= ds[-1]:
            continue
        ref = metrics(values[:a+1])
        dist = sum(((x-y)/scale)**2 for x, y, scale in zip(f, ref, (3,6,10,4,35,1)))
        matches.append((dist, a, change(values[a], values[b])))
    near = [r for _, _, r in sorted(matches)[:30]]
    return dict(asof=str(ds[-1]), ageDays=(origin-ds[-1]).days, close=float(values[-1]),
                hash=snapshot_hash(p), features=f,
                means=[round(float(mean(values[-n:])), 2) for n in (5,20,60)],
                range20=[float(min(values[-20:])), float(max(values[-20:]))],
                analogs=len(near), up=sum(v>0 for v in near),
                average=round(mean(near), 2) if near else None,
                history=[(str(d),round(change(values[-60],p[d]),2)) for d in ds[-60:]])


def direction(a,b):
    return 'U' if b>a else 'D' if b<a else '='


def score(p, calls):
    blind = ''.join(policy()['backtest']['directions'])
    if len(calls) != len(blind) or set(calls)-set('UD'):
        raise ValueError('Provide all 52 masked calls as U or D')
    ds, values = list(p), list(p.values())
    rows = []
    for k, (i, a, b, features) in enumerate(cases(p)):
        valid = a is not None and b is not None and features is not None
        rows.append(dict(i=i+1, blind=blind[i], context=calls[k],
            momentum=('U' if values[a] >= values[a-10] else 'D') if valid else '?',
            start=str(ds[a]) if a is not None else None, end=str(ds[b]) if b is not None else None,
            actual=direction(values[a],values[b]) if valid else '?'))
    rows.sort(key=lambda r: r['i'])
    ok = [r for r in rows if r['actual']!='?']
    hits = {name: sum(r[name]==r['actual'] for r in ok) for name in ('blind','context','momentum')}
    hits.update({k:sum(r['actual']==k for r in ok) for k in 'UD='})
    return dict(historicalReuse=True, planned=len(rows), observed=len(ok), hits=hits, rows=rows)


def settle(p, now):
    forecast = policy()['prospective']
    if now.tzinfo is None:
        raise ValueError('Timezone required')
    now = now.astimezone(TZ)
    base = date.fromisoformat(forecast['base'])
    result = {}
    for key in ['week','fortnight']:
        d = date.fromisoformat(forecast[key])
        if now < datetime(d.year,d.month,d.day,15,tzinfo=TZ):
            result[key] = 'pending'
        elif d not in p or base not in p:
            result[key] = 'missing'
        else:
            result[key] = direction(p[base],p[d])
    return result


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('mode',choices=['mask','snapshot','score','settle'])
    cli.add_argument('csv',type=Path,help='600036 only, unadjusted date,open,close,high,low,...')
    cli.add_argument('--db',type=Path,help='optional existing, quiescent SQLite file')
    cli.add_argument('--asof',type=date.fromisoformat)
    cli.add_argument('--origin',type=date.fromisoformat)
    cli.add_argument('--calls',help='52 masked calls, or omit for the recorded batch')
    cli.add_argument('--compact',action='store_true')
    args=cli.parse_args()
    now=datetime.now(TZ)
    cutoff=now.date() if now.hour>=15 else now.date()-DAY
    if args.asof and args.asof>cutoff:
        cli.error('Cutoff has not closed')
    asof=args.asof or cutoff
    if args.origin and args.origin < asof:
        cli.error('Observation cutoff must not follow the forecast origin')
    if args.mode in ('score','mask'):
        asof=min(asof,date(2026,12,16))
    p=read_prices(args.csv,args.db,asof)
    if args.mode=='mask':
        print('5d% 20d% 60d% vsMA20% rangePercent dailyVol20%')
        print('\n'.join(masked(p)))
        return
    if args.mode=='snapshot':
        data=describe(p,args.origin or asof)
        if args.compact:
            history=data.pop('history')
            print('relative:', ' '.join(str(v) for d,v in history))
            print('dates:', ' '.join(d[5:] for d,v in history))
    elif args.mode=='score':
        calls=args.calls or json.loads((ROOT/'records/context.json').read_text())['masked']
        data=score(p,calls)
        if args.compact:
            rows=data.pop('rows')
            for key in ('blind','context','momentum','actual'):
                print(key,''.join(row[key] for row in rows))
            print('shifts',[(row['i'],row['start'],row['end']) for row in rows
                if not row['start'] or not row['end'] or date.fromisoformat(row['start'])!=date(2024,12,18)+(row['i']-1)*14*DAY
                or date.fromisoformat(row['end'])!=date(2024,12,18)+row['i']*14*DAY])
    else:
        data=settle(p,now)
    print(json.dumps(data,ensure_ascii=False))


if __name__=='__main__':
    main()
