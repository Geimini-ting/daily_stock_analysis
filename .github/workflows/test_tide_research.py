"""Offline public, late, trial and legacy accounting for company forecasts."""
from contextlib import redirect_stdout
from datetime import datetime
from io import StringIO
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import tide_sync as sync


def bj(timestamp):
    return datetime.fromisoformat(timestamp + "+08:00")


class CompanyTests(unittest.TestCase):
    def setUp(self):
        for name in ("socket.getaddrinfo", "socket.socket.connect", "tide_sync.fetch"):
            guard = patch(name, side_effect=AssertionError("offline only"))
            guard.start()
            self.addCleanup(guard.stop)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.archive = self.root / "tide" / "issues"
        self.calls = self.archive / "research" / "calls"
        self.path = self.root / ".github" / "workflows" / "tide_research_seed.json"
        self.path.parent.mkdir(parents=True)
        copyfile(sync.HERE / self.path.name, self.path)
        self.seed = sync.read(self.path)
        self.by_market = {f["m"]: f for f in self.seed["editions"]}
        self.us = self.by_market["US"]["stocks"]
        legacy = sync.read(sync.HERE / "tide_seed.json")
        sessions, _ = sync.calendar(bj("2026-12-31T21:00"))
        self.fx = {m: {d: legacy["portfolio"]["fx"][m] for d in sessions[m]}
                   for m in ("HK", "US")}
        self.bars = {
            row["code"]: {d: dict(open=row["base"], close=row["base"], source="mock")
                          for d in sessions[row["m"]]}
            for row in legacy["stocks"]
        }
        # Include future prices so an early grading error would be observable.
        for s in self.us:
            self.bars.setdefault(s["code"], {})["2026-12-31"] = dict(
                open=s["base"], close=s["targets"][0], closeSources=["a", "b"])
        self.model = Mock(side_effect=AssertionError("no formula fallback"))
        self.public_at = bj("2026-12-31T21:00")

    def run_at(self, timestamp):
        with patch("tide_research.publication", return_value=("a" * 40, self.public_at)), \
                redirect_stdout(StringIO()):
            db = sync.sync(self.root, bj(timestamp), self.bars, self.fx, "offline",
                           choose=self.model, company=True)
        self.model.assert_not_called()
        self.assertEqual(db, sync.read(self.root / "docs" / "tide-live.json"))
        return db

    def test_locked_calls_and_separate_scores(self):
        db = self.run_at("2026-12-31T21:01")
        self.assertEqual(db["id"], "F10-01")
        self.assertEqual(len(db["stocks"]), 30)
        for m in sync.MARKETS:
            edition = self.by_market[m]
            self.assertEqual([s for s in db["stocks"] if s["m"] == m], edition["stocks"])
            self.assertEqual(db["due"][m], edition["due"])
            frozen = sync.read(self.calls / ("2026-12-31-" + m + ".json"))
            self.assertEqual(frozen["commit"], "a" * 40)
            self.assertEqual(frozen["stocks"], edition["stocks"])
        self.assertEqual(db["scoreVersion"], "T10-01")
        self.assertEqual(db["score"]["verified"], 30)
        self.assertEqual(set(db["score"]["days"]), {"2026-12-29"})
        scores = db["research"]
        self.assertEqual(scores["trial"]["matrix"]["US"]["1"], [9, 10])
        self.assertEqual(scores["trial"]["verified"], 10)
        self.assertEqual(scores["public"]["verified"], 0)
        self.assertEqual(scores["public"]["total"], 90)
        self.assertEqual(scores["late"]["total"], 0)
        # No new company file on the next trading day. Never manufacture a new edition.
        later = self.run_at("2027-01-04T19:00")
        self.assertEqual(later["stocks"], db["stocks"])
        self.assertEqual(set(later["issued"].values()), {"2026-12-31"})
        self.assertEqual(len(list(self.archive.glob("*.json"))), 3)

    def test_two_sources_required_and_only_missing_result_retried(self):
        for s, sources in zip(self.us, [["a"], ["a", "a"]]):
            self.bars[s["code"]]["2026-12-31"]["closeSources"] = sources
        pending = self.run_at("2027-01-01T07:00")["research"]["public"]
        self.assertEqual(pending["matrix"]["US"]["1"], [8, 8])
        self.assertEqual(pending["overdue"], 2)
        for s in self.us[:2]:
            self.bars[s["code"]]["2026-12-31"]["closeSources"] = ["a", "b"]
        # A revision to an already recorded observation must not change a grade.
        s = self.us[-1]
        self.bars[s["code"]]["2026-12-31"]["close"] = s["base"]
        scored = self.run_at("2027-01-01T08:00")["research"]["public"]
        self.assertEqual(scored["matrix"]["US"]["1"], [10, 10])
        self.assertEqual(scored["overdue"], 0)
        self.assertEqual(scored["verified"], 10)

    def test_us_opening_is_already_late(self):
        self.public_at = bj("2026-12-31T22:30")
        scores = self.run_at("2027-01-01T07:00")["research"]
        self.assertEqual(scores["eligible"], {"A": True, "HK": True, "US": False})
        self.assertEqual(scores["public"]["total"], 60)
        self.assertEqual(scores["public"]["verified"], 0)
        self.assertEqual(scores["late"]["matrix"]["US"]["1"], [10, 10])
        self.assertEqual(scores["trial"]["matrix"]["US"]["1"], [9, 10])

    def test_reject_changed_forecast(self):
        self.run_at("2026-12-31T21:01")
        self.us[0]["targets"][2] += 1
        sync.save(self.path, self.seed)
        with self.assertRaisesRegex(ValueError, "immutable"):
            self.run_at("2026-12-31T21:02")


if __name__ == "__main__":
    unittest.main()
