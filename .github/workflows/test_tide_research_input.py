"""Check the daily JSON ingestion path without posting a fictitious forecast."""
from copy import deepcopy
import unittest
import test_tide_research as base
import tide_sync as sync


class DailyInputTests(unittest.TestCase):
    def setUp(self):
        self.env = base.CompanyTests()
        self.env.setUp()
        self.addCleanup(self.env.doCleanups)
        self.env.run_at("2026-12-31T21:01")
        self.env.public_at = base.bj("2027-01-04T19:00")

    def prepare(self, m):
        f = deepcopy(self.env.by_market[m])
        f.pop("prices")
        f.update(issue="2027-01-04", cutoff="2027-01-04T18:55:00+08:00",
                 baseDate="2026-12-31" if m == "US" else "2027-01-04")
        calendar, _ = sync.calendar(self.env.public_at)
        f["due"] = sync.targets(calendar[m], f["baseDate"])
        for stock in f["stocks"]:
            quote = self.env.bars.setdefault(stock["code"], {}).setdefault(
                f["baseDate"], {"open":stock["base"], "close":stock["base"],
                                "closeSources":["fixture A","fixture B"]})
            stock["base"] = quote["close"]
        return self.env.root / "tide" / "research" / (f["issue"]+"-"+m+".json"), f

    def test_three_independent_creates_and_idempotent_refresh(self):
        for i, m in enumerate(("A", "HK", "US"), 1):
            path, f = self.prepare(m)
            sync.save(path, f, True)
            result = self.env.run_at("2027-01-04T19:03")
            self.assertEqual(result["issued"][m],f["issue"])
            self.assertEqual(result["research"]["public"]["total"],90+30*i)
            self.assertEqual(sync.read(self.env.calls/path.name)["stocks"],f["stocks"])
            self.assertTrue(result["research"]["eligible"][m])
        again = self.env.run_at("2027-01-04T19:11")
        self.assertEqual(again["research"],result["research"])
        self.assertEqual(again["stocks"],result["stocks"])
        self.assertEqual(again["portfolio"],result["portfolio"])

    def test_wrong_base_never_replaces_last_good_calls(self):
        path, f = self.prepare("HK")
        f["stocks"][0]["base"] += 1
        sync.save(path, f, True)
        result = self.env.run_at("2027-01-04T19:04")
        self.assertEqual(result["issued"]["HK"],"2026-12-31")
        self.assertFalse((self.env.calls/path.name).exists())
        self.assertEqual(result["research"]["public"]["total"],90)
