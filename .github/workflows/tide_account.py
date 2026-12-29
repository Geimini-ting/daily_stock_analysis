"""Paper ledger. No network, file access or executable order submission.

An accounting day means the same local trading date across exchanges. Only
commit it after every participating exchange has closed. A holiday position
carries its last local close and corresponding FX fixing until it trades again.
A missing required quote stops at the last complete day, not at a synthetic fill.
"""
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")
ORDER = ("A", "HK", "US")


def dec(value):
    return Decimal(str(value))


def money(value):
    return float(dec(value).quantize(CENT, rounding=ROUND_HALF_UP))


def good(value):
    return (type(value) in (int, float, Decimal)
            and dec(value).is_finite() and value > 0)


def trade(account, holding, day, side, price, rate, reason):
    # Round fees and principal separately to RMB cents for each transaction.
    gross = money(dec(price) * holding["units"] * rate)
    charge = money(dec(gross) * dec(account["fee"]))
    delta = money((1 if side == "sell" else -1) * dec(gross) - dec(charge))
    balance = money(dec(account["cash"]) + dec(delta))
    if balance < 0:
        return False
    account["cash"] = balance
    event = {k: holding[k] for k in ("m", "code", "name", "units", "batch")}
    event.update(date=day, side=side, price=float(price), fx=float(rate),
                 value=gross, fee=charge, cashFlow=delta, reason=reason,
                 fxDate=account["fxDate"][holding["m"]])
    if side == "buy":
        holding.update(buyDate=day, buyPrice=float(price), cost=-delta)
    else:
        event["profit"] = money(dec(delta) - dec(holding["cost"]))
    account["filled"].append(event)
    return True


def settle_market(account, day, market, orders, prices, fx):
    holdings = account["positions"]
    held = [p for p in holdings if p["m"] == market]
    opening, closing, missing = {}, {}, []

    def get_price(code, field):
        value = (prices.get(code, {}).get(day) or {}).get(field)
        if not good(value):
            missing.append(f"{day} {market} {code} 缺有效" +
                           ("开盘价" if field == "open" else "收盘价"))
            return None
        return dec(value)

    for h in held:
        c = h["code"]
        if h.get("stop"):
            opening[c] = get_price(c, "open")
        else:
            closing[c] = get_price(c, "close")

    new = []
    for order in orders:
        code, base = order["code"], dec(order["base"])
        op = opening[code] = get_price(code, "open")
        if op is None:
            continue
        if op > base * dec("1.03") or op < base * dec("0.93"):
            account["skipped"].append(dict(date=day, m=market, code=code,
                                           price=float(op), reason="跳空超限"))
        else:
            new.append(order)
            closing[code] = get_price(code, "close")

    rate, fx_date = 1, day
    if market != "A":
        # A fixing published after this session must never be used to backfill it.
        rates = {account["fxDate"][market]: account["fx"][market]}
        oldest = (date.fromisoformat(day) - timedelta(days=5)).isoformat()
        rates.update({d: v for d, v in fx.get(market, {}).items() if good(v)})
        fx_date = max((d for d in rates if oldest <= d <= day and good(rates[d])), default=None)
        rate = rates.get(fx_date)
    if good(rate):
        account["fx"][market] = float(rate)
        account["fxDate"][market] = fx_date
    elif held or new:
        missing.append(f"{day} {market} 缺当日或此前 5 个自然日内的人民币汇率")
    if missing or not (held or new):
        return missing
    rate = dec(rate)
    for h in held:
        if h.get("stop"):
            trade(account, h, day, "sell", opening[h["code"]], rate, "次日开盘止损")
            holdings.remove(h)
    for order in new:
        h = deepcopy(order)
        code = h["code"]
        if trade(account, h, day, "buy", opening[code], rate, "分批建仓"):
            holdings.append(h)
        else:
            account["skipped"].append(dict(date=day, m=market, code=code,
                                           price=float(opening[code]), reason="现金不足"))
    for h in list(holdings):
        if h["m"] != market:
            continue
        close = closing[h["code"]]
        if day == account["end"]:
            trade(account, h, day, "sell", close, rate, "到期收盘结算")
            holdings.remove(h)
            continue
        value = money(close * h["units"] * rate)
        h.update(asof=day, close=float(close), fx=float(rate), fxDate=fx_date, value=value,
                 profit=money(dec(value) - dec(h["cost"])),
                 stop=close <= dec(h["buyPrice"]) * dec("0.92"))
    return []


def replay(plan, bars, fx, sessions, asof, previous=None):
    """Advance immutable completed marks; returns only JSON-compatible values.

    asof contains the latest *closed* session per market, never an intraday bar.
    Bars and daily CNY FX may be truncated before settledThrough. Replaying with
    unchanged inputs is a no-op. The initial plan is never mutated.
    """
    p = deepcopy(previous or plan)
    for field in ("start", "end", "capital", "fee", "planned"):
        if plan[field] != p[field]:
            raise ValueError("已登记模拟计划不一致，禁止覆盖历史")
    p.setdefault("fxDate", {m: p["start"] for m in p["fx"]})
    p.setdefault("positions", [])
    p.setdefault("filled", [])
    p.setdefault("skipped", [])
    p.setdefault("closed", False)
    p.setdefault("settledThrough", None)
    p["pending"] = []
    p["basis"] = "按当地交易日合并，参与市场均已收盘才入账。休市沿用上次收盘及对应汇率，交易日取当日或此前 5 个自然日内的最近汇率。"
    if p["closed"]:
        return p
    if len(p["marks"]) > 1 and not p["settledThrough"]:
        raise ValueError("已有历史但缺少核算断点")
    start, end = p["start"], p["end"]
    for d in (start, end):
        date.fromisoformat(d)
    active = {o["m"] for o in plan["planned"]}
    if not active <= set(ORDER):
        raise ValueError("未知模拟市场")
    calendar, due = {}, {}
    for m in ORDER:
        if m not in active:
            continue
        dates = sorted({d for d in sessions.get(m, []) if start <= d <= end
                        and (d > start or m == "US")})
        if not dates or not asof.get(m):
            p["pending"].append(f"{m} 缺交易日历或收盘时间")
            continue
        calendar[m] = dates
        for order in plan["planned"]:
            if order["m"] != m:
                continue
            batch = order["batch"]
            if batch not in (1, 2) or not good(order["base"]) or not good(order["units"]):
                raise ValueError("模拟计划数量、基准或批次无效")
            if len(dates) >= batch:
                due.setdefault((m, dates[batch-1]), []).append(order)
    if p["pending"]:
        return p
    days = sorted({d for dates in calendar.values() for d in dates})
    for d in days:
        if p["settledThrough"] and d <= p["settledThrough"]:
            continue
        markets = [m for m in calendar if d in calendar[m]]
        if any(d > asof[m] for m in markets):
            break
        # Atomic update: if one venue is missing, don't double book other venues on retry.
        trial = deepcopy(p)
        for m in markets:
            p["pending"].extend(settle_market(trial, d, m, due.get((m,d), []), bars, fx))
        if d == end and trial["positions"]:
            p["pending"].append(f"{end} 到期持仓未全部结算")
        if p["pending"]:
            break
        eq = money(dec(trial["cash"]) + sum(dec(h["value"]) for h in trial["positions"]))
        profit = money(dec(eq) - dec(p["net"]))
        trial.update(net=eq, settledThrough=d, closed=d == end, estFirst=None)
        trial["marks"].append(dict(date=d, net=eq, cash=trial["cash"], profit=profit,
                                   label="到期结算" if d == end else "当地收盘",
                                   fx=trial["fx"].copy(), fxDate=trial["fxDate"].copy()))
        p = trial
    return p
