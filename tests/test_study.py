import importlib.util
import json
import sqlite3
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

base = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("study", base / "skills/cmb-fortnight/scripts/study.py")
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


class Checks(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.csv = Path(self.tmp.name) / '600036.csv'
        self.csv.write_text('2026-12-16,10,10,11,9\n2026-12-17,10,11,12,9\n')
        days = [date(2024, 1, 1)+timedelta(days=n) for n in range(1081)]
        self.p = {d:100+i%31 for i,d in enumerate(days) if d.weekday()<5}

    def test_cutoff(self):
        self.assertEqual(len(s.read_prices(self.csv,asof=date(2026,12,16))),1)
        d = date(2025,1,15)
        def one():
            return next(f for i,a,b,f in s.cases(self.p) if i==2)
        before = one()
        for k in self.p:
            if k>d:
                self.p[k] *= 2
        self.assertEqual(before,one())
        self.assertEqual(len(s.masked(self.p)),52)

    def test_frozen(self):
        self.assertTrue(s.policy()['historicalReuse'])
        self.assertEqual(len(s.score(self.p, 'D'*52)['rows']),52)
        with self.assertRaises(ValueError):
            s.score(self.p,'U'*51)
        with self.assertRaises(ValueError):
            s.score(self.p,'?'*52)

    def test_ties_and_missing(self):
        p = dict.fromkeys(self.p,100)
        result = s.score(p,'U'*52)
        self.assertEqual(result['hits']['='],52)
        self.assertEqual(result['hits']['context'],0)
        self.assertEqual(s.score({},'U'*52)['observed'],0)

    def test_quiet_database(self):
        db = self.csv.with_suffix('.db')
        conn = sqlite3.connect(db)
        conn.execute('create table daily_prices(code text,day text,data text)')
        conn.execute('insert into daily_prices values(?,?,?)',
                     ('600036','2026-12-18',json.dumps(dict(day='2026-12-18',close=12))))
        conn.commit()
        conn.close()
        before = db.read_bytes()
        self.assertEqual(len(s.read_prices(self.csv,db)),3)
        self.assertEqual(before,db.read_bytes())
        Path(str(db)+'-wal').write_bytes(b'x')
        with self.assertRaises(ValueError):
            s.read_prices(self.csv,db)

    def test_conflicts(self):
        for line in ('2026-12-16,10,11,12,9','2026-12-18,10,14,11,9'):
            self.csv.write_text('2026-12-16,10,10,11,9\n'+line+'\n')
            with self.assertRaises(ValueError):
                s.read_prices(self.csv)

    def test_settlement(self):
        now = datetime(2027,1,6,15,tzinfo=s.TZ)
        p = {date(2026,12,23):10, date(2027,1,6):11}
        self.assertEqual(s.settle(p,now-timedelta(seconds=1))['fortnight'],'pending')
        self.assertEqual(s.settle(p,now),dict(week='missing',fortnight='U'))
        self.assertEqual(s.settle({date(2027,1,6):11},now)['fortnight'],'missing')

    def test_window(self):
        self.assertEqual(s.anchors([date(2025,2,5)], date(2025,1,29),0),[0])
        self.assertEqual(s.anchors([date(2025,2,6)], date(2025,1,29),0),[None])
        for _,a,b,_ in s.cases(self.p):
            self.assertLess(a,b)


if __name__=='__main__':
    unittest.main()
