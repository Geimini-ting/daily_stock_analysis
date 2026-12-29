"""Offline end-to-end tests. All forecasts and ledgers are in a temporary directory."""
import contextlib
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
import io
import json
import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import tide_sync as sync

FIRST, SECOND, THIRD = "2026-12-29", "2026-12-30", "2026-12-31"


def moment(day, hm="07:00"):
    return datetime.fromisoformat(day + "T" + hm + ":00+08:00")


def money(v):
    return Decimal(str(v)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.archive = self.root / "tide" / "issues"
        self.seed = sync.read(sync.HERE / "tide_seed.json")
        self.calendar, _ = sync.calendar(moment(FIRST, "20:00"))
        self.fx = {m: {d: self.seed["portfolio"]["fx"][m] for d in days}
                   for m,days in self.calendar.items() if m != "A"}
        # Future bars are deliberately present. Nothing may use a result early.
        self.bars = {
            r["code"]: {d:dict(open=r["base"], close=r["base"], volume=10000, source="test")
                        for d in self.calendar[r["m"]]}
            for r in self.seed["stocks"]
        }
        self.published = []
        # We never call live feeds. Fail immediately if a dependency tries networking.
        for name in ("socket.getaddrinfo", "socket.socket.connect", "tide_sync.fetch"):
            blocker = patch(name, side_effect=AssertionError("network forbidden in sync tests"))
            blocker.start()
            self.addCleanup(blocker.stop)
        self.assertTrue((sync.HERE / "tide_template.html").is_file())

    def choose(self, market, pool, bars, base, cutoff):
        self.published.append((market,base,cutoff))
        rows = []
        for s in self.seed["stocks"]:
            if s["m"] != market:
                continue
            q = bars.get(s["code"], {}).get(base, {}).get("close")
            if not q:
                continue
            rows.append(dict(s, base=q, targets=[round(q*1.01,3),round(q*.99,3),q]))
        return rows

    def sync_at(self, day, hm="07:00", choose=None):
        with contextlib.redirect_stdout(io.StringIO()):
            db = sync.sync(self.root, moment(day,hm), self.bars, self.fx, "offline",
                           choose=self.choose if choose is None else choose)
        docs = self.root / "docs"
        self.assertEqual(db,sync.read(docs/"tide-live.json"))
        html = (docs/"index.html").read_text(encoding="utf8")
        self.assertEqual(html,(docs/"next.html").read_text(encoding="utf8"))
        self.assertNotIn("%%DATA%%",html)
        embedded = re.search(r'<script[^>]*id=["\']data["\'][^>]*>(.*?)</script>',html,re.S)
        self.assertIsNotNone(embedded)
        self.assertEqual(json.loads(embedded[1]), db)
        self.assertEqual(db["score"],sync.read(self.root/"tide"/"accuracy.json"))
        self.assertEqual(db["portfolio"],sync.read(self.root/"tide"/"portfolio.json"))
        self.assertEqual(db["score"]["verified"],len(self.grades()))
        self.assertEqual(db["score"]["total"],db["score"]["verified"]+sum(
            n for rows in db["score"]["calendar"].values() for m,t,n in rows))
        p = db["portfolio"]
        self.assertAlmostEqual(p["net"],p["cash"]+sum(x["value"] for x in p["positions"]))
        return db

    def grades(self):
        return sync.read(self.root/"tide"/"grades.json")

    def test_seed_calendar_and_no_lookahead(self):
        with self.assertRaises(ValueError):
            self.sync_at(FIRST,"19:53")
        d = self.sync_at(FIRST,"19:54")
        self.assertFalse(self.published)
        self.assertEqual((d["score"]["total"],d["score"]["verified"]),(90,0))
        self.assertEqual(len(d["stocks"]),30)
        self.assertEqual(d["portfolio"]["net"],50000)
        self.assertEqual(d["portfolio"]["filled"],[])
        self.assertEqual(len(list(self.archive.glob("*.json"))),3)
        for m,days in self.calendar.items():
            self.assertEqual(sync.targets(days,d["baseDate"][m]),d["due"][m])
            self.assertNotIn("2027-01-01",days)
            self.assertEqual("2027-01-18" in days,m!="US")
            self.assertEqual(sync.targets(days,THIRD)[0],"2027-01-04")
        self.assertEqual(d["due"]["US"],[FIRST,THIRD,"2027-01-20"])
        self.assertEqual(d["due"]["HK"],[SECOND,"2027-01-04","2027-01-20"])
        self.assertEqual(self.sync_at(SECOND,"04:59")["score"]["verified"],0)

    def test_us_then_evening_followed_by_next_day(self):
        self.sync_at(FIRST,"20:00")
        morning = self.sync_at(SECOND)
        self.assertEqual(morning["score"]["verified"],10)
        self.assertEqual({(r["m"],r["due"],r["h"]) for r in self.grades().values()},
                         {("US",FIRST,1)})
        self.assertEqual(len(morning["portfolio"]["positions"]),3)
        self.assertFalse(self.published)
        evening = self.sync_at(SECOND,"18:00")
        self.assertEqual((evening["score"]["total"],evening["score"]["verified"]),(180,30))
        self.assertEqual(evening["issued"],{m:SECOND for m in sync.MARKETS})
        self.assertEqual(evening["baseDate"],{"A":SECOND,"HK":SECOND,"US":FIRST})
        self.assertEqual(len(self.published),3)
        self.assertEqual(evening["portfolio"]["settledThrough"],FIRST)
        snapshots = {p:p.read_bytes() for p in self.archive.glob("*.json")}
        self.assertEqual(len(snapshots),6)
        repeat = self.sync_at(SECOND,"18:00")
        self.assertEqual(evening,repeat)
        self.assertEqual(len(self.published),3)
        before = self.grades()
        self.bars["CRWD"][FIRST]["close"] *= 2
        next_day = self.sync_at(THIRD)
        self.assertEqual(next_day["score"]["verified"],40)
        self.assertEqual(len(next_day["portfolio"]["positions"]),4)
        after = self.grades()
        for key,value in before.items():
            self.assertEqual(after[key],value)
        self.assertEqual(self.sync_at(THIRD,"18:10")["score"]["verified"],60)
        for f,contents in snapshots.items():
            self.assertEqual(f.read_bytes(),contents)

    def test_missing_quotes_retry_no_catch_up_forecast(self):
        self.sync_at(FIRST,"20:00")
        bar = self.bars["CRWD"].pop(FIRST)
        late = self.sync_at(SECOND,"18:05")
        self.assertEqual(late["score"]["overdue"],1)
        self.assertEqual(late["score"]["verified"],29)
        self.assertTrue(late["portfolio"]["pending"])
        self.assertFalse(late["portfolio"]["filled"])
        self.assertEqual(late["issued"]["US"],FIRST)
        self.bars["CRWD"][FIRST] = bar
        retry = self.sync_at(SECOND,"22:45")
        self.assertEqual(retry["score"]["overdue"],0)
        self.assertEqual(retry["score"]["verified"],30)
        self.assertFalse(retry["portfolio"]["pending"])
        self.assertEqual(len(retry["portfolio"]["filled"]),3)
        self.assertEqual(retry["issued"]["US"],FIRST)
        self.sync_at(THIRD,"18:15")
        self.assertFalse((self.archive/(SECOND+"-US.json")).exists())
        self.assertTrue((self.archive/(THIRD+"-US.json")).exists())

    def test_late_asian_release_and_holiday(self):
        self.bars["000938"].pop(SECOND)
        d = self.sync_at(SECOND,"18:10")
        self.assertEqual(d["issued"]["A"],FIRST)
        self.bars["000938"][SECOND] = dict(open=24.26,close=24.26,volume=1)
        d = self.sync_at(THIRD,"17:30")
        self.assertEqual(d["issued"]["A"],THIRD)
        self.assertFalse((self.archive/(SECOND+"-A.json")).exists())
        n = len(self.published)
        holiday = self.sync_at("2027-01-01","18:00")
        self.assertEqual(len(self.published),n)
        self.assertEqual(set(holiday["issued"].values()),{THIRD})
        only_asia = self.sync_at("2027-01-18","18:10")
        self.assertEqual(only_asia["issued"],dict(A="2027-01-18",HK="2027-01-18",US=THIRD))

    def test_seed_all_terms_and_terminal_account(self):
        # No scheduled research at morning checks, even after a long hiatus.
        for day, n in [("2027-01-01",40),("2027-01-05",60),("2027-01-21",90)]:
            db=self.sync_at(day)
            self.assertEqual(db["score"]["verified"],n)
        self.assertFalse(self.published)
        self.assertEqual(db["score"]["total"],90)
        for m in sync.MARKETS:
            for j,t in enumerate(sync.TERMS):
                cohort = [s for s in self.seed["stocks"] if s["m"]==m]
                flat = sum(s["targets"][j]==s["base"] for s in cohort)
                self.assertEqual(db["score"]["matrix"][m][str(t)],[flat,10])
        p=self.sync_at("2027-01-30")["portfolio"]
        self.assertTrue(p["closed"])
        self.assertEqual(p["settledThrough"],"2027-01-29")
        self.assertEqual(p["positions"],[])
        self.assertEqual(len(p["filled"]),16)
        self.assertEqual(len(list(self.archive.glob("*.json"))),3)
        # With flat prices and FX only entry and exit costs reduce equity.
        portfolio=self.seed["portfolio"]
        charged=Decimal("0")
        for order in portfolio["planned"]:
            gross=money(Decimal(str(order["base"]))*order["units"]*Decimal(str(portfolio["fx"][order["m"]])))
            charged+=2*money(gross*Decimal(str(portfolio["fee"])))
        self.assertEqual(money(p["net"]),Decimal(50000)-charged)
        self.assertAlmostEqual(sum(mark["profit"] for mark in p["marks"]),p["net"]-50000)
        self.assertEqual(self.sync_at("2027-01-31")["portfolio"],p)

    def test_direction_scores_exclude_legacy_and_reject_changes(self):
        self.sync_at(FIRST, "20:00")
        legacy = []
        for i, stock in enumerate(s for s in self.seed["stocks"] if s["m"] == "US"):
            # Alternate correct and incorrect calls, with one exact flat close.
            side = (stock["targets"][0] > stock["base"]) - (stock["targets"][0] < stock["base"])
            actual = side if i % 2 == 0 else (-side or 1)
            if i == 9 and side:
                actual = 0
            self.bars[stock["code"]][FIRST]["close"] = stock["base"] + actual * 0.1
            if i < 5:
                legacy.append(dict(group="legacy", market="US", issue=FIRST, code=stock["code"],
                                   horizon=1, status="verified", base=3, estimate=4, actual=4))
        sync.save(self.root / "docs" / "scoreboard.json", {"rows":legacy})
        morning = self.sync_at(SECOND)
        self.assertEqual(morning["legacy"]["US"], [5, 5, 0])
        self.assertEqual(morning["score"]["matrix"]["US"]["1"], [5, 10])
        self.assertEqual(morning["score"]["correct"], 5)
        self.assertEqual(morning["score"]["verified"], 10)
        self.assertEqual(morning["score"]["days"][FIRST]["US"], [5, 10])
        log = self.grades()
        item = next(iter(log.values()))
        item["hit"] = not item["hit"]
        sync.save(self.root / "tide" / "grades.json", log)
        with self.assertRaises(ValueError):
            self.sync_at(SECOND)

    def test_production_model_with_synthetic_prices(self):
        # Exercise the real model through sync, disabling the external news adapter.
        pool = sync.universe(self.seed["stocks"])
        first = date.fromisoformat(FIRST)
        history = [(first-timedelta(days=i)).isoformat() for i in range(120,0,-1)
                   if (first-timedelta(days=i)).weekday()<5]
        for i,s in enumerate(pool):
            code = s["code"]
            self.bars.setdefault(code,{})
            base = self.bars[code][FIRST]["close"] if FIRST in self.bars[code] else 100
            for j,day in enumerate(history+[FIRST,SECOND]):
                price=round(base*(1+.028*math.sin(j*.5+i)),3)
                self.bars[code][day]=dict(open=price*.99,close=price,volume=5000+j)
        def offline(*args):
            return sync.select(*args,news=False)
        d = self.sync_at(SECOND,"18:00",offline)
        self.assertEqual(d["issued"],{m:SECOND for m in sync.MARKETS})
        for m in sync.MARKETS:
            f=sync.read(self.archive/(SECOND+"-"+m+".json"))
            self.assertEqual(len(f["stocks"]),10)
            self.assertEqual({s["evidence"]["lastSession"] for s in f["stocks"]},{f["baseDate"]})
            self.assertTrue(all(len(xs)==21 for xs in f["prices"].values()))


if __name__ == "__main__":
    unittest.main()
