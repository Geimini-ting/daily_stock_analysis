"""Daily cash-equity prices and CNY exchange rates. No storage or order entry.

asof supplies the last *completed* exchange session for each market. Dates
are exchange-local, gaps stay gaps, and FX dates are quote dates, not fills.
The caller must explicitly require the relevant session before using a bar.
"""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import logging
import math
import re
import threading
import time
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import requests

LOG = logging.getLogger(__name__)
ZONE = {"A": "Asia/Shanghai", "HK": "Asia/Hong_Kong", "US": "America/New_York"}
CURRENCY = {"A": "CNY", "HK": "HKD", "US": "USD"}
FIELDS = ("open", "high", "low", "close", "volume")
DAY = timedelta(days=1)
SPAN = timedelta(days=185)
NYSE = set("ANET DELL HPE GLW COHR ORCL CRM NOW SNOW NET IBM TSM BABA SHOP UBER SAP".split())
PATTERN = {"A": r"[036][0-9]{5}", "HK": r"[0-9]{5}", "US": r"[A-Z]{1,6}(?:[.-][A-Z])?"}
BAD = (ValueError, KeyError, TypeError, IndexError, OverflowError, OSError, AttributeError)


class _Client:
    """Bound parallel requests and pace each upstream independently per run."""

    def __init__(self):
        self.lock = threading.Lock()
        self.next = defaultdict(float)
        self.blocked = set()
        self.failures = defaultdict(int)

    def get(self, url, **params):
        host = urlsplit(url).hostname
        for attempt in range(2):
            with self.lock:
                if host in self.blocked:
                    raise ValueError("upstream temporarily unavailable")
                slot = max(time.monotonic(), self.next[host])
                self.next[host] = slot + 0.25
            time.sleep(max(0, slot - time.monotonic()))
            try:
                res = requests.get(url, params=params, timeout=(3.5, 7),
                                   headers={"User-Agent": "Mozilla/5.0 (compatible; TideResearch/1.0)"})
                if res.status_code in (403, 429):
                    with self.lock:
                        self.blocked.add(host)
                    raise ValueError("provider denied request")
                res.raise_for_status()
                with self.lock:
                    self.failures[host] = 0
                return res
            except requests.RequestException as exc:
                if exc.response is not None and 400 <= exc.response.status_code < 500:
                    raise
                with self.lock:
                    self.failures[host] += 1
                    if self.failures[host] >= 8:
                        self.blocked.add(host)
                if attempt:
                    raise
                time.sleep(0.65)


def _limit(m, requested, now):
    here = now.astimezone(ZoneInfo(ZONE[m]))
    # Guard against an accidentally future asof, even during a delayed run.
    end = {"A": (15, 0), "HK": (16, 10), "US": (16, 0)}[m]
    return min(requested, here.date() - DAY if (here.hour, here.minute) < end else here.date())


def _day(s, end):
    d = date.fromisoformat(s)
    return d.isoformat() == s and end - SPAN <= d <= end and d.weekday() < 5


def _positive(v):
    if isinstance(v, bool):
        raise ValueError("boolean quote")
    n = float(v)
    if not math.isfinite(n) or n <= 0:
        raise ValueError("invalid quote")
    return n


def _clean(rows, end, source):
    out, conflicts = {}, set()
    for raw in rows:
        try:
            d, op, hi, lo, cl, volume = raw
            if not _day(d, end) or d in conflicts:
                continue
            vals = [_positive(v) for v in (op, hi, lo, cl, volume)]
            op, hi, lo, cl, volume = vals
            if not (lo <= min(op, cl) <= max(op, cl) <= hi):
                continue
            bar = dict(zip(FIELDS, vals), source=source)
            if d in out and out[d] != bar:
                conflicts.add(d)
                del out[d]
            else:
                out[d] = bar
        except BAD:
            continue
    return dict(sorted(out.items()))


def _symbols(m, c):
    if m == "A":
        return (c + (".SS" if c[0] == "6" else ".SZ"), ("sh" if c[0] == "6" else "sz") + c)
    if m == "HK":
        return f"{int(c):04d}.HK", "hk" + c
    return c.replace(".", "-"), "us" + c + (".N" if c in NYSE else ".OQ")


def _chart(client, symbol, end, zone, host, currency):
    tz = ZoneInfo(zone)
    def epoch(d):
        return int(datetime.combine(d, datetime.min.time(), tz).timestamp())
    data = client.get(f"https://query{host}.finance.yahoo.com/v8/finance/chart/{symbol}",
                      period1=epoch(end - SPAN), period2=epoch(end + DAY), interval="1d",
                      includePrePost="false", events="splits").json()["chart"]["result"][0]
    meta = data["meta"]
    if meta["symbol"].upper() != symbol or meta.get("currency", currency) != currency:
        raise ValueError("unexpected ticker or quote currency")
    if meta.get("dataGranularity", "1d") != "1d":
        raise ValueError("not daily bars")
    if symbol.endswith("=X"):
        tz = ZoneInfo(meta.get("exchangeTimezoneName") or zone)
    quote = data["indicators"]["quote"][0]
    # Yahoo rewrites pre-split historical rows even in quote.close. Discard
    # that segment and prefer a longer, explicitly unadjusted backup series.
    last_split = max((int(s["date"]) for s in data.get("events", {}).get("splits", {}).values()), default=0)
    for i, stamp in enumerate(data["timestamp"]):
        try:
            if stamp < last_split:
                continue
            d = datetime.fromtimestamp(stamp, tz).date().isoformat()
            if _day(d, end):
                values = [quote[k][i] if quote.get(k) else None for k in FIELDS]
                yield (d, *values)
        except BAD:
            continue


def _tencent(client, ticker, m, end):
    resp = client.get("https://web.ifzq.gtimg.cn/appstock/app/kline/kline",
                      param=f"{ticker},day,{end-SPAN},{end},180,")
    for row in resp.json()["data"][ticker]["day"]:
        try:
            # Tencent order is date, open, close, high, low, volume.
            yield (row[0], row[1], row[3], row[4], row[2],
                   _positive(row[5]) * (100 if m == "A" else 1))
        except BAD:
            continue


def _sina(client, ticker):
    url = "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"
    for row in client.get(url, symbol=ticker, scale=240, ma="no", datalen=180).json():
        try:
            yield (row["day"][:10], *(row[f] for f in FIELDS))
        except BAD:
            continue


def _stockanalysis(client, m, code):
    path = {"US": "stocks/" + code.lower(), "HK": "quote/hkg/" + code.lstrip("0").zfill(4),
            "A": "quote/" + ("sha/" if code[0] == "6" else "she/") + code}[m]
    page = client.get("https://stockanalysis.com/" + path + "/history/").text
    for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", page, re.S):
        cells = [re.sub("<[^>]+>", "", td).strip().replace(",", "")
                 for td in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S)]
        if len(cells) == 8:
            try:
                d = datetime.strptime(cells[0], "%b %d %Y").date()
                yield (d.isoformat(), *cells[1:5], cells[7])
            except BAD:
                continue


def _agree(a, b):
    return all(math.isclose(a[k], b[k], rel_tol=0.0005, abs_tol=0.0051) for k in ("open", "close"))


def _company_closes(feeds, places):
    """Yield close-only evidence. An opening discrepancy cannot disprove a close."""
    votes = defaultdict(lambda: defaultdict(set))
    for feed in feeds:
        for day, bar in feed.items():
            votes[day][round(bar["close"], places)].add(bar["source"])
    for day, groups in sorted(votes.items()):
        total = sum(len(names) for names in groups.values())
        for price, names in groups.items():
            # One feed may corroborate a submitted base, but can never grade it.
            if len(names) * 2 > total:
                yield day, dict(close=price, closeSources=sorted(names))
                break


def _history(client, m, code, end, company_closes=None):
    symbol, ticker = _symbols(m, code)
    feeds = []
    tried = set()
    def add(name, rows):
        tried.add(name)
        try:
            feed = _clean(rows, end, name)
            if feed:
                feeds.append(feed)
                return True
        except BAD as exc:
            LOG.debug("%s %s: %s", code, name, type(exc).__name__)
        return False

    for host in (1, 2):
        if add("Yahoo", _chart(client, symbol, end, ZONE[m], host, CURRENCY[m])):
            break
    add("Tencent", _tencent(client, ticker, m, end))
    key = end.isoformat()
    def need_more():
        latest = [f[key] for f in feeds if key in f]
        return (not latest or max(map(len, feeds), default=0) < 80 or
                (len(latest) > 1 and not _agree(latest[0], latest[1])))
    if m == "A" and need_more():
        add("Sina", _sina(client, ticker))
    if need_more():
        add("Stock Analysis", _stockanalysis(client, m, code))
    if not feeds:
        LOG.warning("%s %s: no daily quotes", m, code)
        return {}
    # Keep volume units consistent across the entire returned time series.
    # Stable max favours Yahoo for equally complete sources. Do not settle
    # conflicting open/close prices without a majority of independent feeds.
    main = max(feeds, key=lambda f: (key in f, min(len(f), 90), max(f)))
    out = {}
    places = 3 if m == 'HK' else 2
    for d, b in main.items():
        other = [f[d] for f in feeds if f is not main and d in f]
        if other and 1 + sum(_agree(b, r) for r in other) <= (1 + len(other)) // 2:
            continue
        out[d] = {**b, 'close':round(b['close'],places), 'open':round(b['open'],places)}

    # Preserve the original OHLC selection for the paper account and older
    # forecasts. Extra feeds are evidence only, never replacements for a bar.
    # _agree's relative tolerance is too broad for research settlement.
    def sources(day, bar):
        names = [bar["source"]]
        for feed in feeds:
            row = feed.get(day)
            if (row and row["source"] not in names and
                    round(row["close"], places) == bar["close"]):
                names.append(row["source"])
        return names

    # Also cover a late retry of a previously missed close. Each extra query
    # retrieves a whole series once, subject to the shared timeout and breaker.
    recent = sorted({key}.union(*(f.keys() for f in feeds)))[-30:]
    for name, provider in (("Sina", lambda: _sina(client, ticker)),
                           ("Stock Analysis", lambda: _stockanalysis(client, m, code))):
        if name in tried or (name == "Sina" and m != "A"):
            continue
        if not any(d not in out or len(sources(d, out[d])) < 2 for d in recent):
            break
        add(name, provider())
    # A lagging primary can be outvoted by two matching secondary daily bars.
    # Require an exact majority for BOTH prices before filling any paper-account gap.
    for d in recent:
        if d in out:
            continue
        rows = [f[d] for f in feeds if d in f]
        pairs = defaultdict(list)
        for row in rows:
            pair = (round(row["open"], places), round(row["close"], places))
            pairs[pair].append(row)
        for (op, cl), group in pairs.items():
            if len({r["source"] for r in group}) >= 2 and len(group)*2 > len(rows):
                out[d] = {**group[0], "open": op, "close": cl}
                break
        if d == key and d not in out:
            LOG.warning("%s %s: disputed %s open/close %s", m, code, d,
                        [(row["source"], round(row["open"], places),
                          round(row["close"], places)) for row in rows])
    out = dict(sorted(out.items()))
    for d, bar in out.items():
        bar["closeSources"] = sources(d, bar)
    if company_closes is not None:
        company_closes.update(_company_closes(feeds, places))
        if len(company_closes.get(key, {}).get("closeSources", [])) < 2:
            LOG.warning("%s %s: research close needs verification for %s", m, code, key)
    if key not in out:
        LOG.warning("%s %s: no reliable close for %s", m, code, key)
    return out


def _rate(m, v):
    x = _positive(v)
    if not (3 < x < 15 if m == "US" else 0.4 < x < 1.8):
        raise ValueError("FX outside sanity range")
    return x


def _rates(client, ends, now):
    out = {"US": {}, "HK": {}}
    local = now.astimezone(ZoneInfo("America/New_York"))
    fx_close = local.date() - DAY if local.hour < 17 else local.date()
    for m, symbol in (("US", "CNY=X"), ("HK", "HKDCNY=X")):
        end = min(ends[m], fx_close)
        for host in (1, 2):
            try:
                for row in _chart(client, symbol, end, "Europe/London", host, "CNY"):
                    try:
                        out[m][row[0]] = _rate(m, row[4])
                    except BAD:
                        continue
                if out[m]:
                    break
            except BAD:
                continue
    if any(len(v) < 90 or min(ends[m], fx_close).isoformat() not in v for m, v in out.items()):
        try:
            end = min(max(ends.values()), fx_close)
            ref = client.get(f"https://api.frankfurter.dev/v1/{end-SPAN}..{end}",
                             base="USD", symbols="CNY,HKD").json()
            if ref["base"] != "USD":
                raise ValueError("unexpected FX base")
            for d, quote in ref["rates"].items():
                for m in out:
                    try:
                        if _day(d, min(ends[m], fx_close)):
                            divisor = _positive(quote["HKD"]) if m == "HK" else 1
                            out[m].setdefault(d, _rate(m, _positive(quote["CNY"]) / divisor))
                    except BAD:
                        continue
        except BAD as exc:
            LOG.debug("FX fallback failed: %s", type(exc).__name__)
    return {m: dict(sorted(v.items())) for m, v in out.items()}


def fetch(stocks, asof, *, company_closes=None):
    """Return (bars keyed by code and date, CNY rates keyed by US/HK and date)."""
    now = datetime.now(timezone.utc)
    ends = {m: _limit(m, date.fromisoformat(asof[m]), now) for m in ZONE}
    client = _Client()
    jobs = {}
    for stock in stocks:
        m, code = stock["m"], stock["code"]
        if m not in PATTERN or not re.fullmatch(PATTERN[m], code):
            raise ValueError("invalid market or code")
        jobs[code] = m
    with ThreadPoolExecutor(max_workers=6) as pool:
        fx = pool.submit(_rates, client, ends, now)
        pending = {c: pool.submit(_history, client, m, c, ends[m],
                                  company_closes.setdefault(c, {}) if company_closes is not None else None)
                   for c, m in jobs.items()}
        return {c: task.result() for c, task in pending.items()}, fx.result()
