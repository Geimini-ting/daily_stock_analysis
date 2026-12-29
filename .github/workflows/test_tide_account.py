"""Deterministic in-memory scenarios, never used by the live paper ledger."""
from copy import deepcopy
import json
import unittest
from tide_account import replay

START, NEXT, THIRD, JAN, END = "2026-12-29", "2026-12-30", "2026-12-31", "2027-01-04", "2027-01-29"
DATES = [START, NEXT, THIRD, JAN, END]
MARKETS = ("A", "HK", "US")


def cutoff(d):
    return {m: d for m in MARKETS}


def setup_account():
    return dict(start=START, end=END, capital=50000, net=50000, cash=50000, fee=0.003,
                fx={"US": 6.7002, "HK": .85475, "A": 1}, filled=[], marks=[
                    dict(date=START+" 19:54", profit=0, cash=50000, net=50000, label="建账")],
                planned=[dict(code=c, name=c, m=m, base=b, batch=i, units=u) for c,m,b,i,u in [
                    ("000938","A",24.26,2,200),("002463","A",68.58,2,100),
                    ("002938","A",41.27,1,100),("09988","HK",80.9,2,100),
                    ("00268","HK",8.37,2,1000),("CRWD","US",259.28,1,4),
                    ("AVGO","US",404.12,1,2),("STX","US",606.51,1,1)]])


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.plan = setup_account()
        self.bars = {o["code"]:{d:{"open":o["base"], "close":o["base"]} for d in DATES}
                     for o in self.plan["planned"]}
        self.cal = {m:DATES[:] for m in MARKETS}
        self.fx = {m:{d:v for d in DATES} for m,v in self.plan["fx"].items()}

    def run_to(self, day, prev=None):
        return replay(self.plan, self.bars, self.fx, self.cal, cutoff(day), prev)

    def test_partial_and_batch(self):
        p = self.run_to("2026-12-28")
        self.assertFalse(p["positions"])
        p = self.run_to(START,p)
        self.assertEqual([x["m"] for x in p["positions"]], ["US"]*3)
        q = replay(self.plan,self.bars,self.fx,self.cal,{"A":NEXT,"HK":NEXT,"US":START},p)
        self.assertEqual(p,q)
        self.assertEqual(len(self.run_to(NEXT,p)["positions"]),4)
        r = self.run_to(THIRD,p)
        self.assertEqual(len(r["positions"]),8)
        self.assertAlmostEqual(r["cash"],3526.79,delta=.03)
        self.assertEqual(self.plan,setup_account())

    def test_no_retroactive_fills(self):
        p = self.run_to(THIRD)
        self.bars["AVGO"][NEXT]["open"] = 9999
        self.bars["STX"].pop(START)
        self.assertEqual(self.run_to(THIRD,p),p)
        self.assertEqual(self.run_to(END,p)["marks"][:4],p["marks"])

    def test_missing_price_rollback(self):
        first = self.run_to(START)
        prev = self.run_to(END)
        self.bars["00268"][THIRD].pop("close")
        p = self.run_to(END,first)
        self.assertEqual(p["settledThrough"],NEXT)
        self.assertIn("00268",p["pending"][0])
        self.assertEqual(self.run_to(END,p),p)
        self.bars["00268"][THIRD]["close"] = 8.37
        self.assertEqual(prev,self.run_to(END,p))

    def test_older_fx_not_future_fx(self):
        self.fx["US"] = {END:7.12}
        self.fx["HK"] = {END:.95}
        p = self.run_to(END)
        self.assertEqual(p["settledThrough"],THIRD)
        self.assertIn("汇率"," ".join(p["pending"]))
        self.assertEqual(p["fxDate"]["US"],START)
        self.assertEqual(p["fx"]["HK"],.85475)
        self.fx["US"][NEXT]=6.9
        self.fx["HK"][NEXT]=.9
        q = self.run_to(JAN,p)
        self.assertEqual(q["settledThrough"],JAN)
        self.assertEqual(q["marks"][-1]["fxDate"]["US"],NEXT)
        self.assertEqual(q["fx"]["US"],6.9)

    def test_gap_limits(self):
        self.bars["000938"][THIRD]["open"] = 24.9878
        self.bars["002463"][THIRD]["open"] = 70.64
        self.bars["AVGO"][START]["open"] = 375.83
        self.bars["STX"][START]["open"] = 564.0543
        p = self.run_to(THIRD)
        self.assertEqual({o["code"] for o in p["skipped"]},{"002463","AVGO"})

    def test_stop_next_local_open(self):
        self.bars["CRWD"][START]["close"] = 238.5376
        self.cal["US"].remove(NEXT)
        self.bars["CRWD"][THIRD]["open"] = 203.75
        p = self.run_to(NEXT)
        self.assertTrue(p["positions"][0]["stop"])
        x = self.run_to(END,p)
        sales = [t for t in x["filled"] if t["side"]=="sell" and t["code"]=="CRWD"]
        self.assertEqual([(s["date"],s["price"]) for s in sales],[(THIRD,203.75)])

    def test_final_close(self):
        self.bars["STX"][END]["close"] = 511
        p = self.run_to(END)
        self.assertEqual(p["cash"],p["net"])
        self.assertTrue(p["closed"])
        self.assertEqual(p["positions"],[])
        self.assertEqual(len(p["filled"]),16)
        self.assertEqual(p,self.run_to(END,json.loads(json.dumps(p))))
        self.assertAlmostEqual(sum(t["cashFlow"] for t in p["filled"]),p["net"]-50000)
        self.assertAlmostEqual(sum(t["profit"] for t in p["marks"]),p["net"]-50000)
        self.assertTrue(all(t["fee"]>0 for t in p["filled"]))

    def test_no_negative_cash(self):
        self.plan["capital"]=self.plan["net"]=self.plan["cash"]=1000
        p=self.run_to(END)
        self.assertFalse(p["positions"])
        self.assertEqual(len(p["skipped"]),8)
        self.assertEqual(p["cash"],1000)


if __name__ == "__main__":
    unittest.main()
