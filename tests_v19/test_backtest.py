import unittest,datetime as dt,tempfile,hashlib
from pathlib import Path
from market_v19.backtest import *
def fixture():
    d=dt.date(2024,1,1)
    return [(d+dt.timedelta(days=i),100+i,102+i,99+i,101+i,10.) for i in range(240)]
class Tests(unittest.TestCase):
    def test_cash(self):
        r=simulate(fixture(),"cash",21,240)
        self.assertEqual(r["ending_eur"],5000)
    def test_cost(self):
        r=fixture()
        self.assertLess(simulate(r,"buy_hold",21,240,20,10)["ending_eur"],simulate(r,"buy_hold",21,240,0,0)["ending_eur"])
    def test_causal(self):
        r=fixture()
        a=simulate(r,"momentum20",21,100)
        self.assertEqual(a,simulate(r[:100],"momentum20",21,100))
    def test_all_rules(self):
        r=fixture()
        for rule in RULES:
            self.assertEqual(len(simulate(r,rule,21,240)["daily_net"]),219)
    def test_compare(self):
        r=fixture()
        out=compare({"BTC":r,"ETH":r},start=21,end=240)
        self.assertEqual(len(out["rows"]),8)
        self.assertFalse(out["promotion_allowed"])
    def test_rights_and_gap(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.csv"
            p.write_text("day,open,high,low,close,volume\n2024-01-01,1,2,1,2,1\n2024-01-03,1,2,1,2,1\n")
            m={"symbol":"BTC","venue":"fixture","quote":"EUR","scope":"private_offline_research","cost_eur":0,"permission_ref":"fictional test","sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"reviewed":True}
            with self.assertRaisesRegex(ValueError,"continuity"): load(p,m)
            with self.assertRaisesRegex(ValueError,"provenance"): load(p,{**m,"reviewed":False})
