import unittest
from copy import deepcopy
from settle import DOCS,score,validate,metrics,finished,json,datetime,ZoneInfo,quote,date,timedelta
TZ=ZoneInfo('Asia/Shanghai')
SEED=json.loads((DOCS/'forecast-2026-12-29.json').read_text())

def current():
    b=deepcopy(SEED)
    b.update(date='2026-12-30',quoteCutoff='2026-12-30T18:00:00+08:00')
    for m in b['markets']:
        us=m['market']=='US'
        base=date(2026,12,29 if us else 30)
        days=[str(base+timedelta(days=i)) for i in range(1,32)]
        days=[z for z in days if date.fromisoformat(z).weekday()<5 and z!='2027-01-01' and not (us and z=='2027-01-18')][:15]
        m.update(asof=str(base),sessions=days,version='v1',review='test',skip='test',
                 candidates=[p['code'] for p in m['picks']]+['x','y'])
        for p in m['picks']:
            p.update(d5=9,sourceDate='2026-12-28')
            for t in p['targets']:
                t['date']=days[t['sessions']-1]
    return b

class TestLedger(unittest.TestCase):
    def test_future(self):
        a=score([SEED],{},datetime(2026,12,30,15,20,tzinfo=TZ),self.fail)
        self.assertEqual(metrics(a['rows'])['pending'],45)
        self.assertFalse(finished('US','2026-12-30',datetime(2026,12,31,4,55,tzinfo=TZ)))
        self.assertTrue(finished('US','2026-12-30',datetime(2026,12,31,5,36,tzinfo=TZ)))
    def test_grading(self):
        def bars(k):
            v={'300308':390,'000938':24,'300454':184.43,'002463':69}.get(k[1])
            return [{'2026-12-30':v}]*2
        now=datetime(2026,12,30,15,40,tzinfo=TZ)
        a=score([SEED],{},now,bars)
        self.assertEqual([metrics(a['rows'])[k] for k in ['hits','n','missing','pending']],[2,4,1,40])
        self.assertEqual(quote([{'x':1},{'x':2}],'x')[1],'conflict')
        self.assertEqual(quote([{'y':1}]*2,'x')[1],'missing')
        b=score([SEED],a,now,lambda k:[{'2026-12-30':42}]*2)
        self.assertEqual(metrics(b['rows'])['hits'],3)
        self.assertEqual(score([SEED],b,now,self.fail),b)
    def test_periods(self):
        b=current()
        data={(m['market'],p['code']):{t['date']:t['price'] for t in p['targets']}
              for m in b['markets'] for p in m['picks']}
        last=datetime(2027,1,25,tzinfo=TZ)
        result=score([b],{},last,lambda k:[data[k]]*2)
        self.assertEqual(metrics(result['rows'])['hits'],45)
        self.assertEqual([x['n'] for x in result['summary']],[5]*9+[0]*9)
        with self.assertRaises(ValueError):score([b,b],{},last,self.fail)
        b['markets'][0]['picks'][0]['targets'][2]['date']='2027-01-01'
        with self.assertRaises(ValueError):validate(b)
    def test_split(self):
        b=current()
        now=datetime(2026,12,31,6,tzinfo=TZ)
        a=score([b],{},now,lambda k:[{'2026-12-29':1,'2026-12-30':265}]*2)
        self.assertEqual(metrics(a['rows'])['missing'],5)
        self.assertEqual(score([b],a,now,self.fail),a)
