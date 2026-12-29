"""Offline invariants only. No live prices or performance claims."""
from datetime import date, timedelta
import json
import math
from pathlib import Path
import unittest

import tide_model as tm

BASE = '2026-12-28'
CUT = '2026-12-29T09:00:00+08:00'


def synthetic(stocks):
    d = date.fromisoformat(BASE)
    days = []
    while len(days) < 85:
        if d.weekday() < 5:
            days.append(d.isoformat())
        d -= timedelta(days=1)
    out = {}
    for i, s in enumerate(stocks):
        p = 20+i
        out[s['code']] = data = {}
        for j, day in enumerate(reversed(days)):
            change = .013*math.sin(i*.43+j*.5) + .0005*(i%6-2)
            data[day] = dict(open=p, close=p*(1+change), volume=5000+j, source='synthetic')
            p *= 1+change
    return out


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.stocks = tm.universe([])
        self.bars = synthetic(self.stocks)

    def run_model(self, m='US', cut=CUT):
        return tm.select(m, self.stocks, self.bars, BASE, cut, news=False)

    def test_identity(self):
        seed = Path(__file__).with_name('tide_seed.json')
        if seed.exists():
            stocks = tm.universe(json.loads(seed.read_text())['stocks'])
            for m in tm.EXTRA:
                self.assertEqual(sum(i['m']==m for i in stocks), 24)
            self.assertEqual(len(stocks), len({i['code'] for i in stocks}))
            self.assertEqual(stocks, tm.universe(stocks))
            for s in stocks:
                self.assertEqual(set(s), {'code','m','name','sector'})
                self.assertRegex(s['code'], {'A':'^[0-9]{6}$','HK':'^[0-9]{5}$','US':'^[A-Z]+$'}[s['m']])

    def test_ten_by_three(self):
        for m in tm.EXTRA:
            selected = self.run_model(m)
            self.assertEqual(len({s['code'] for s in selected}), 10)
            json.dumps(selected, allow_nan=False)
            for row in selected:
                self.assertEqual(m, row['m'])
                self.assertEqual(self.bars[row['code']][BASE]['close'], row['base'])
                self.assertEqual(len(row['targets']), 3)
                self.assertTrue(all(p>0 for p in row['targets']))
                self.assertEqual(row['evidence']['newsStatus'], 'off')
                self.assertEqual(row['evidence']['trainRows'], [(85-20-h)*14 for h in tm.TERMS])

    def test_future_and_unclosed_session(self):
        before = self.run_model()
        for data in self.bars.values():
            data['2026-12-29'] = dict(close=9e6, open=10, volume=6)
        self.assertEqual(self.run_model(), before)
        self.assertEqual(self.run_model(cut='2026-12-28T15:59:00-05:00'), [])
        with self.assertRaises(ValueError):
            self.run_model(cut='2026-12-28T20:00:00')

    def test_missing_and_liquidity(self):
        bad = [s['code'] for s in self.stocks if s['m']=='US'][:5]
        self.bars[bad[0]][BASE]['close'] = float('nan')
        self.bars[bad[1]][BASE]['asof'] = '2026-12-29T15:00:00+08:00'
        self.bars[bad[2]][BASE]['close'] *= 2
        for day in sorted(self.bars[bad[3]])[-3:]:
            self.bars[bad[3]][day]['volume'] = 1
        self.assertEqual(len(self.run_model()), 10)
        del self.bars[bad[4]][BASE]
        self.assertEqual(self.run_model(), [])

    def test_volume_units(self):
        before = self.run_model()
        for i, bars in enumerate(self.bars.values()):
            for row in bars.values():
                row['volume'] *= (100 if i%2 else 1000)
        self.assertEqual(before, self.run_model())

    def test_news_date_company_and_uncertainty(self):
        def item(t, title):
            return '<item><pubDate>'+t+'</pubDate><title>'+title+'</title></item>'
        now = 'Tue, 29 Dec 2026 01:00:00 GMT'
        one = item(now, 'Nvidia beats estimates')
        xml = ('<rss>'+one+one+item(now,'Intel cuts guidance')+
               item(now,'Nvidia wins contract?')+
               item('Tue, 29 Dec 2026 01:00:01 GMT','Nvidia cuts guidance')+
               item('Thu, 24 Dec 2026 22:00:00 GMT','Nvidia wins contract')+
               item('missing date', 'Nvidia profit warning')+'</rss>')
        rows = tm._news_rows(xml, 'Nvidia', tm._stamp(CUT))
        self.assertEqual([r['signal'] for r in rows], [1, 0])
        xml = '<rss>'+item(now, 'Artificial intelligence beats estimates')+'</rss>'
        self.assertEqual(tm._news_rows(xml, 'Intel', tm._stamp(CUT)), [])


if __name__ == '__main__':
    unittest.main()
