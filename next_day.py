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


def prices(code):
    sym = ("sh" if code[0]=="6" else "sz") + code
    try:
        url = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=" + sym + ",day,,,28,"
        with urlopen(url, timeout=16) as resp:
            payload = json.loads(resp.read(500000))["data"][sym]
        rows = [(date.fromisoformat(r[0]), *map(float, r[2:6])) for r in reversed(payload["day"])]
        stamp = datetime.strptime(payload["qt"][sym][30], "%Y%m%d%H%M%S")
        if stamp.date() != rows[0][0] or stamp.hour < 15:
            return []
        return rows
    except Exception as exc:
        print(code, type(exc).__name__)
        return []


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


def calibrated_price(close, raw):
    """Retain 1/4 of the original move in cents. On a tie, round away from zero."""
    start = round(100 * close)
    delta = round(100 * raw) - start
    cents = (abs(delta) + 2) // 4
    return (start + (cents if delta >= 0 else -cents)) / 100


def issue(d, quotes):
    picks = [r for c in POOL if (r:=rank(c, quotes.get(c,[]), d))]
    if len(picks) < 25:
        raise ValueError("Fewer than 25 confirmed closes. No new publication.")
    picks.sort(key=lambda x:(-x["score"],x["code"]))
    # Preserve the original ranking and raw price so the two estimates can be compared.
    selected = picks[:5]
    for p in selected:
        p["rawPrice"] = p["price"]
        p["price"] = calibrated_price(p["close"], p["rawPrice"])
        p["pct"] = round(100 * (p["price"] / p["close"] - 1), 2)
    return dict(asof=str(d),target=str(next_day(d)),valid=len(picks),
                up=sum(x["change"]>0 for x in picks),picks=selected,method="v2-quarter")


def update(log,d,quotes):
    if log and log[-1]["asof"]>=str(d):
        return False
    new = issue(d,quotes)
    # Append results separately. Never rewrite a forecast, even after a missed day.
    done = {x["date"] for period in log for x in period.get("results",[]) if all(x["actual"])}
    for prev in log[-15:]:
        due = prev["target"]
        if due>str(d) or due in done:
            continue
        actual = [next((r[1] for r in quotes.get(p["code"],[]) if str(r[0])==due and valid(r)),None)
                  for p in prev["picks"]]
        saved = next((x["actual"] for period in reversed(log) for x in period.get("results",[]) if x["date"]==due),[None]*5)
        actual = [old or newval for old,newval in zip(saved,actual)]
        new.setdefault("results",[]).append(dict(date=due,actual=actual))
    log.append(new)
    return True


if __name__ == "__main__":
    now = datetime.now(TZ)
    today = now.date()
    if now.hour < 15 or not trading(today):
        print("Market not closed today")
    else:
        log = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else []
        if log and log[-1]["asof"]>=str(today):
            print("Already recorded",today)
        else:
            with ThreadPoolExecutor(max_workers=4) as pool:
                quotes = dict(zip(POOL,pool.map(prices,POOL)))
            if datetime.now(TZ).date()!=today:
                raise RuntimeError("Day changed")
            if update(log,today,quotes):
                LOG.parent.mkdir(exist_ok=True)
                LOG.write_text(json.dumps(log,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
                print(today,log[-1]["valid"],log[-1]["target"])
