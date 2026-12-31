"""Immutable, time-checked company calls. Keep old model and trial ledgers separate."""
from datetime import datetime, time
from pathlib import Path
import json
import re
import subprocess
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
BJ = ZoneInfo("Asia/Shanghai")
NY = ZoneInfo("America/New_York")
MODEL = "F10-01"
FIELDS = {"model","issue","m","cutoff","baseDate","due","stocks"}
ROW = {"m","code","name","sector","base","targets"}

def publication(root, path):
    """Use the repository commit, not just the author's stated research timestamp."""
    out = subprocess.check_output(["git", "log", "-1", "--format=%H %cI", "--",
        str(path.relative_to(root))], cwd=root, text=True).strip().split()
    if len(out) != 2:
        raise ValueError("missing public commit")
    return out[0], datetime.fromisoformat(out[1]).astimezone(BJ)

def validate(f, allowed, sessions, now, valid, targets):
    if set(f) - {"prices"} != FIELDS or f["model"] != MODEL:
        raise ValueError("incorrect version or unexpected fields")
    m = f["m"]
    lock = datetime.fromisoformat(f["cutoff"])
    if lock.tzinfo is None or lock > now or lock.astimezone(BJ).date().isoformat()!=f["issue"]:
        raise ValueError("bad issue time")
    base = f["baseDate"]
    if m not in sessions or base not in sessions[m] or f["due"]!=targets(sessions[m],base):
        raise ValueError("bad market or target calendar")
    zone=NY if m=="US" else BJ
    opening=datetime.combine(datetime.fromisoformat(f["due"][0]).date(), time(9,30),zone)
    if m=="US":
        if f["due"][0]!=f["issue"] or lock>=opening:
            raise ValueError("not a premarket US edition")
    elif base!=f["issue"] or lock<datetime.fromisoformat(base+"T"+("15:00" if m=="A" else "12:10")).replace(tzinfo=BJ):
        raise ValueError("invalid Asian closing session")
    if m=="HK" and lock.astimezone(BJ).time()<time(16,10) and base[5:] not in ("12-31","12-24","02-05"):
        raise ValueError("early HK issue")
    if not valid(f["stocks"],m):
        raise ValueError("need ten companies with three targets each")
    for s in f["stocks"]:
        if (set(s)!=ROW or len(s["targets"])!=3 or not isinstance(s["targets"],list)
                or (m,s["code"]) not in allowed
                or not all(isinstance(s[k],str) and 0<len(s[k])<=45 and '<' not in s[k]
                           for k in ("name","sector"))):
            raise ValueError("unexpected company or data field")
    return opening

def research(root, now, bars, asof, sessions, pool, api):
    read,save,grade,valid,targets = api
    root=Path(root).resolve()
    data = root/"tide"/"research"
    registry = root/"tide"/"issues"/"research"
    registry.mkdir(parents=True,exist_ok=True)
    data.mkdir(parents=True,exist_ok=True)
    (data/"README.md").write_text((HERE/"tide_research.md").read_text(encoding="utf8"),encoding="utf8")
    allowed={(s["m"],s["code"]) for s in pool}
    seed_path=root/".github"/"workflows"/"tide_research_seed.json"
    seed=read(seed_path)
    warnings=[]
    frozen=registry/"calls"
    initial=seed["editions"]
    call_path=lambda f: frozen/(f["issue"]+"-"+f["m"]+".json")
    def register(path, f):
        opening=validate(f,allowed,sessions,now,valid,targets)
        dest=call_path(f)
        prev=read(dest)
        if prev:
            if any(prev[k]!=f[k] for k in FIELDS):
                raise ValueError("published forecast is immutable")
            return
        sha, public=publication(root,path)
        if public < datetime.fromisoformat(f["cutoff"]) or public>now:
            raise ValueError("inconsistent timestamp")
        if public>=opening and path!=seed_path:
            raise ValueError("late submission")
        if path!=seed_path:
            prices={}
            for s in f["stocks"]:
                history=bars.get(s["code"],{})
                base=history.get(f["baseDate"],{}).get("close")
                if not base or abs(base-s["base"])>0.0051:
                    raise ValueError("base close not confirmed")
                prices[s["code"]]=[day["close"] for d,day in sorted(history.items()) if d<=f["baseDate"]][-20:]
            f["prices"]=prices
        for s in f["stocks"]:
            series=f["prices"].get(s["code"],[])
            if not series or abs(series[-1]-s["base"])>0.0051:
                raise ValueError("price series and base differ")
        save(dest,dict(f,commit=sha,publicAt=public.isoformat(timespec="seconds"),onTime=public<opening),True)
    for f in initial:
        register(seed_path,f)
    for path in sorted(data.glob("*.json")):
        try:
            f=read(path)
            if (not re.fullmatch(r"\d{4}-\d\d-\d\d-(?:A|HK|US)\.json",path.name)
                    or set(f)!=FIELDS or path.name!=f["issue"]+"-"+f["m"]+".json"):
                raise ValueError("wrong input name or fields")
            register(path,f)
        except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError) as exc:
            print("Research input held:",path.name,type(exc).__name__)
            warnings.append("公司研判文件待复核")
    records=[read(p) for p in sorted(frozen.glob("*.json"))]
    if len({(r["m"],r["baseDate"]) for r in records})!=len(records):
        raise ValueError("duplicate market and base")
    published=[r for r in records if r["onTime"]]
    late=[r for r in records if not r["onTime"]]
    trial=seed["trial"]
    # Only a confirmed close from two sources may enter the independent ledger.
    settled={}
    for c,series in bars.items():
        for d,bar in series.items():
            sources=sorted(set(bar.get("closeSources",[])))
            if len(sources)>=2:
                settled.setdefault(c,{})[d]=dict(bar,source=" + ".join(sources))
    def score(batch, name, quotes):
        path=registry/(name+"-grades.json")
        ledger=read(path,{})
        stats=grade(batch,quotes,asof,ledger)
        save(path,ledger)
        save(registry/(name+"-accuracy.json"),stats)
        return stats
    stats=score(published,"public",settled)
    trial_quotes={code:dict(values) for code,values in settled.items()}
    for c,v in trial["actuals"].items():
        trial_quotes.setdefault(c,{})[trial["due"][0]]=dict(close=v,source="Stock Analysis + Tencent")
    trial_stats=score([trial],"trial",trial_quotes)
    late_stats=score(late,"late",settled)
    latest={r["m"]:r for r in records}
    state={m:("按期发布" if r["onTime"] else "延迟公开") if r["issue"]==now.date().isoformat()
           else "最近一期" for m,r in latest.items()}
    meta=dict(public=stats,trial=trial_stats,late=late_stats,
              publicAt={m:r["publicAt"] for m,r in latest.items()},
              eligible={m:r["onTime"] for m,r in latest.items()})
    return latest,state,meta,warnings
