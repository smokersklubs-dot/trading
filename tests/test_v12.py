import unittest
from decimal import Decimal as D
from unittest.mock import patch
from quant_studio import multi_bot_v12 as m

def config(ident,symbol="BTC/USD",strategy="scalp_v9",priority=50,allocation=1000):
    return {"id":ident,"name":ident,"strategy":strategy,"symbol":symbol,"allocation_bps":allocation,"priority":priority}
def cmd(s,action,**kw):return m.control(s,action,**kw)[0]
def ready(*configs):
    s=m.new_state()
    for c in configs:
        s=cmd(s,"create_bot",config=c);s=cmd(s,"activate",bot_id=c["id"])
    return cmd(s,"start")
def advance(s,n):
    while n:
        k=min(n,12);s=cmd(s,"advance",count=k);n-=k
    return s
class MultiBotTests(unittest.TestCase):
    def test_priority_and_common_cash(self):
        s=ready(config("low",priority=10),config("high",priority=90),config("eth","ETH/USD"))
        s=advance(s,2);v=m.view(s)
        self.assertEqual(D(v["reserved"]),2000)
        self.assertEqual(D(v["cash"]),10000)
        self.assertEqual(D(v["free_cash"]),8000)
        self.assertEqual(D(s["bots"]["low"]["reserved"]),0)
        self.assertEqual(D(s["bots"]["high"]["reserved"]),1000)
        self.assertGreater(s["bots"]["low"]["refusals"],0)
        s=advance(s,1);v=m.view(s)
        self.assertEqual(D(v["reserved"]),0)
        self.assertEqual(s["bots"]["high"]["entries"],1)
        self.assertEqual(s["bots"]["eth"]["entries"],1)
        self.assertEqual(s["bots"]["low"]["entries"],0)
        self.assertGreaterEqual(D(v["cash"]),8000)
    def test_tie_break_and_determinism(self):
        a,b=config("a"),config("b")
        s=advance(ready(a,b),12);t=advance(ready(b,a),12)
        self.assertEqual(s,t)
        self.assertGreater(s["bots"]["a"]["entries"],0)
    def test_pause_releases_reservation(self):
        s=advance(ready(config("a")),2)
        s=cmd(s,"pause",bot_id="a")
        self.assertEqual(D(m.view(s)["reserved"]),0)
        s=advance(s,1);self.assertEqual(s["bots"]["a"]["entries"],0)
        s=cmd(s,"activate",bot_id="a");s=advance(s,5)
        self.assertEqual(s["bots"]["a"]["entries"],1)
    def test_stop_closes_only_on_later_quote(self):
        s=advance(ready(config("a")),3)
        s=cmd(s,"stop",bot_id="a")
        self.assertGreater(D(s["bots"]["a"]["qty"]),0)
        self.assertEqual(s["bots"]["a"]["closed"],0)
        s=advance(s,1);self.assertGreater(D(s["bots"]["a"]["qty"]),0)
        s=advance(s,1);self.assertEqual(D(s["bots"]["a"]["qty"]),0)
        self.assertEqual(s["bots"]["a"]["closed"],1)
        with self.assertRaises(ValueError):cmd(s,"activate",bot_id="a")
    def test_global_stop_cancels_buys(self):
        s=advance(ready(config("a"),config("b","ETH/USD")),2)
        s=cmd(s,"global_stop")
        self.assertEqual(D(m.view(s)["reserved"]),0)
        s=advance(s,12)
        self.assertTrue(s["global_halt"])
        self.assertTrue(all(b["entries"]==0 for b in s["bots"].values()))
        with self.assertRaises(ValueError):cmd(s,"activate",bot_id="a")
    def test_budget_limit(self):
        with patch.object(m,"GLOBAL_BUDGET",D(".15")):
            s=advance(ready(config("a",priority=90),config("b","ETH/USD")),2)
            self.assertEqual(D(m.view(s)["reserved"]),1000)
            self.assertEqual(s["bots"]["b"]["refusals"],1)
    def test_global_drawdown_latch(self):
        s=ready(config("trend",strategy="trend_continuation"),config("eth","ETH/USD",strategy="trend_continuation"))
        s=advance(s,42)
        self.assertTrue(s["global_halt"])
        self.assertEqual(s["global_reason"],"global_drawdown")
        self.assertGreaterEqual(D(s["max_drawdown_pct"]),5)
        count=sum(b["entries"] for b in s["bots"].values())
        s=advance(s,30)
        self.assertEqual(sum(b["entries"] for b in s["bots"].values()),count)
        self.assertEqual(s["status"],"completed")
    def test_partial_exit_blocks_reentry(self):
        original=m.book
        def book(t,sym):
            q=original(t,sym)
            return q|{"bid_qty":"0.001"} if t>=7 and sym=="BTC/USD" else q
        with patch.object(m,"book",book):
            s=advance(ready(config("a")),12)
        self.assertTrue(s["global_halt"])
        self.assertTrue(s["bots"]["a"]["unresolved"])
        self.assertEqual(s["bots"]["a"]["partial_exits"],1)
        self.assertGreater(D(s["bots"]["a"]["qty"]),0)
        self.assertEqual(s["bots"]["a"]["entries"],1)
    def test_accounting_each_tick(self):
        s=ready(config("trend",strategy="trend_continuation"),config("low",priority=10),config("eth","ETH/USD"))
        for _ in range(m.TICKS):
            s=advance(s,1);v=m.view(s)
            self.assertGreaterEqual(D(v["free_cash"]),0)
            self.assertAlmostEqual(float(v["equity"]),float(D(v["cash"])+D(v["marked_exposure"])),places=8)
            self.assertAlmostEqual(float(v["equity"]),10000+float(v["realized"])+float(v["unrealized"]),places=8)
    def test_factory_validation(self):
        s=m.new_state()
        for bad in (config("bad",allocation=1001),config("bad",symbol="fake"),config("bad",strategy="unknown")):
            with self.assertRaises(ValueError):cmd(s,"create_bot",config=bad)
        s=cmd(s,"create_bot",config=config("ok"))
        with self.assertRaises(ValueError):cmd(s,"create_bot",config=config("ok"))
        s=cmd(s,"start")
        with self.assertRaises(ValueError):cmd(s,"create_bot",config=config("new"))
        with self.assertRaises(ValueError):cmd(s,"advance",count=13)
