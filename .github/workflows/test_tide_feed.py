"""Offline regression tests. All upstream calls use fixtures."""
import unittest
from datetime import date, datetime, timezone
from unittest.mock import Mock, patch

import tide_feed as tf

D = "2025-06-17"
END = date.fromisoformat(D)
NOW = datetime(2025, 6, 18, 1, tzinfo=timezone.utc)
ROW = (D, 10, 12, 9, 11, 500)


def chart(symbol, currency, close=11):
    stamp = int(datetime(2025, 6, 17, 13, 30, tzinfo=timezone.utc).timestamp())
    return {"chart": {"result": [{
        "meta": {"symbol": symbol, "currency": currency},
        "timestamp": [stamp, stamp + 86400],
        "indicators": {"quote": [{
            "open": [10, 20], "high": [12, 22], "low": [9, 19],
            "close": [close, 21], "volume": [500, 1234]
        }], "adjclose": [{"adjclose": [8, 17]}]}
    }]}}


class Tests(unittest.TestCase):
    def test_symbols(self):
        self.assertEqual(tf._symbols("HK", "00992"), ("0992.HK", "hk00992"))
        self.assertEqual(tf._symbols("HK", "81234")[0], "81234.HK")
        self.assertEqual(tf._symbols("A", "688001")[0], "688001.SS")
        self.assertEqual(tf._symbols("A", "300001")[0], "300001.SZ")
        self.assertEqual(tf._symbols("A", "002463")[1], "sz002463")
        self.assertEqual(tf._symbols("US", "GLW")[1], "usGLW.N")
        self.assertEqual(tf._symbols("US", "NVDA")[1], "usNVDA.OQ")

    def test_bad_bars(self):
        for x in [("2025-06-18", *ROW[1:]), ("2025-06-15", *ROW[1:]),
                  ("2023-11-07", *ROW[1:]), (*ROW[:-1], 0), (*ROW[:-1], None),
                  (*ROW[:-1], float("inf")), (D, True, 12, 9, 11, 2),
                  (D, 10, 11, 13, 11, 100), (D, 10, 12, 9, "NaN", 4)]:
            self.assertFalse(tf._clean([x], END, "test"))
        self.assertFalse(tf._clean([ROW, (*ROW[:-2], 12, 500), ROW], END, "test"))
        self.assertEqual(tf._clean([ROW], END, "test")[D]["close"], 11)

    def test_market_clock(self):
        active = datetime(2025, 6, 17, 14, tzinfo=timezone.utc)
        self.assertEqual(tf._limit("US", END, active), END - tf.DAY)
        self.assertEqual(tf._limit("HK", END, active), END)
        self.assertEqual(tf._limit("A", END + tf.DAY, active), END)
        self.assertEqual(tf._limit("HK", END, active.replace(hour=8)), END - tf.DAY)

    def test_yahoo_raw_not_adjusted(self):
        client = Mock()
        obj = chart("NVDA", "USD")
        client.get.return_value.json.return_value = obj
        self.assertEqual(list(tf._chart(client, "NVDA", END, tf.ZONE["US"], 1, "USD")), [ROW])
        with self.assertRaises(ValueError):
            list(tf._chart(client, "MSFT", END, tf.ZONE["US"], 1, "USD"))
        obj["chart"]["result"][0]["events"] = {"splits": {"a": {"date": 1750230000}}}
        self.assertFalse(list(tf._chart(client, "NVDA", END, tf.ZONE["US"], 1, "USD")))

    def test_tencent_order_and_units(self):
        c = Mock()
        c.get.return_value.json.return_value = {"data": {"sz002463": {
            "day": [[D, "10", "11", "12", "9", "5"]], "qfqday": [[D, 1, 1, 1, 1, 1]]
        }}}
        clean = tf._clean(tf._tencent(c, "sz002463", "A", END), END, "Tencent")
        self.assertEqual(clean, tf._clean([ROW], END, "Tencent"))

    def test_consensus_or_missing(self):
        with patch.object(tf, "_chart", return_value=[ROW]), \
                patch.object(tf, "_tencent", return_value=[(*ROW[:-2], 10, 500)]), \
                patch.object(tf, "_stockanalysis", return_value=[]):
            self.assertNotIn(D, tf._history(Mock(), "US", "NVDA", END))

    def test_exact_secondary_pair_can_fill_missing_paper_bar(self):
        stale = (D, 10, 10, 10, 10, 5)
        with patch.object(tf, "_chart", return_value=[stale]), \
                patch.object(tf, "_tencent", return_value=[ROW]), \
                patch.object(tf, "_stockanalysis", return_value=[ROW]):
            account = tf._history(Mock(), "US", "NVDA", END)
        self.assertEqual(account[D]["close"], 11)
        self.assertEqual(account[D]["open"], 10)
        self.assertEqual(account[D]["closeSources"], ["Tencent", "Stock Analysis"])

    def test_disputed_open_does_not_erase_verified_close(self):
        evidence = {}
        with patch.object(tf, "_chart", return_value=[ROW]), \
                patch.object(tf, "_tencent", return_value=[(D, 10.5, 12, 9, 11, 600)]), \
                patch.object(tf, "_stockanalysis", return_value=[]):
            account = tf._history(Mock(), "US", "NVDA", END, evidence)
        self.assertNotIn(D, account)
        self.assertEqual(evidence[D], dict(close=11, closeSources=["Tencent", "Yahoo"]))

    def test_research_dispute_needs_independent_majority(self):
        def source(name, price):
            return tf._clean([(*ROW[:-2], price, 500)], END, name)
        feeds = [source("a", 10), source("b", 11)]
        self.assertFalse(dict(tf._company_closes(feeds, 2)))
        feeds.append(source("c", 11))
        self.assertEqual(dict(tf._company_closes(feeds, 2))[D]["closeSources"], ["b", "c"])
        feeds.append(source("d", 10))
        self.assertFalse(dict(tf._company_closes(feeds, 2)))

    def test_close_sources_exact_currency_precision(self):
        # A one-cent disagreement at $600 passes the old relative comparison
        # but cannot count as independent verification of the close.
        for market, code, price, mismatch in [
                ("US", "NVDA", 600.0, 600.01), ("HK", "00992", 10.0, 10.001)]:
            with self.subTest(market=market):
                rows = [(D, price, price+1, price-1, price, 500)]
                alt = [(*rows[0][:-2], mismatch, 500)]
                with patch.object(tf, "_chart", return_value=rows), \
                        patch.object(tf, "_tencent", return_value=alt), \
                        patch.object(tf, "_stockanalysis", return_value=[]) as backup:
                    bar = tf._history(Mock(), market, code, END)[D]
                    self.assertEqual(bar["source"], "Yahoo")
                    self.assertEqual(bar["closeSources"], ["Yahoo"])
                    backup.assert_called_once()
                    backup.return_value = [(*rows[0][:-2], price + 0.000001, 800)]
                    bar = tf._history(Mock(), market, code, END)[D]
                    self.assertEqual(bar["closeSources"], ["Yahoo", "Stock Analysis"])

    def test_history_backfills_evidence_without_replacing_bars(self):
        rows = [((END-tf.DAY*i).isoformat(), *ROW[1:]) for i in range(120)
                if (END-tf.DAY*i).weekday() < 5]
        previous = rows[1][0]
        with patch.object(tf, "_chart", return_value=rows), \
                patch.object(tf, "_tencent", return_value=[ROW]), \
                patch.object(tf, "_sina", return_value=[(previous, 11, 13, 9, 11, 800)]), \
                patch.object(tf, "_stockanalysis", return_value=[]) as backup:
            bars = tf._history(Mock(), "A", "002463", END)
            self.assertEqual(bars[D]["closeSources"], ["Yahoo", "Tencent"])
            self.assertEqual(bars[previous]["closeSources"], ["Yahoo", "Sina"])
            self.assertEqual(bars[previous]["open"], 10)
            self.assertEqual(bars[previous]["volume"], 500)
            self.assertEqual(bars[previous]["source"], "Yahoo")
            self.assertEqual(bars[rows[2][0]]["closeSources"], ["Yahoo"])
            backup.assert_called_once()

    def test_long_single_feed_still_requests_confirmation(self):
        rows = [((END-tf.DAY*i).isoformat(), *ROW[1:]) for i in range(120)
                if (END-tf.DAY*i).weekday() < 5]
        with patch.object(tf, "_chart", side_effect=[[], rows]), \
                patch.object(tf, "_tencent", return_value=[]), \
                patch.object(tf, "_sina", return_value=rows) as backup, \
                patch.object(tf, "_stockanalysis", return_value=[]) as unused:
            bars = tf._history(Mock(), "A", "002463", END)
            self.assertEqual(bars[D]["closeSources"], ["Yahoo", "Sina"])
            backup.assert_called_once()
            unused.assert_not_called()

    def test_fx_cross_no_future(self):
        c = Mock()
        c.get.return_value.json.return_value = {"base": "USD", "rates": {
            D: {"CNY": 7, "HKD": 8}, "2025-06-18": {"CNY": 8, "HKD": 8},
            "2025-06-16": {"HKD": 0, "CNY": -1}}}
        with patch.object(tf, "_chart", return_value=[]):
            got = tf._rates(c, {"HK": END, "US": END}, NOW)
        self.assertEqual(got, {"US": {D: 7}, "HK": {D: 0.875}})

    def test_fetch_fallback(self):
        with patch.object(tf._Client, "get", side_effect=tf.requests.Timeout()), \
                patch.object(tf, "_sina", return_value=[ROW]):
            data, fx = tf.fetch([{"m": "A", "code": "002463"}], dict.fromkeys(tf.ZONE, D))
        self.assertEqual(data["002463"][D]["source"], "Sina")
        self.assertEqual(data["002463"][D]["closeSources"], ["Sina"])
        self.assertEqual(fx, {"US": {}, "HK": {}})

    def test_retry_and_breaker(self):
        client = tf._Client()
        with patch.object(tf.time, "sleep"), patch.object(tf.requests, "get") as get:
            get.side_effect = [tf.requests.Timeout(), Mock(status_code=429)]
            for _ in range(2):
                with self.assertRaises(ValueError):
                    client.get("https://example.test/history")
            self.assertEqual(get.call_count, 2)


if __name__ == "__main__":
    unittest.main()
