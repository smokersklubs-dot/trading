import unittest
from decimal import Decimal as D,localcontext
from market_v8.events import NS
from market_v13.engine import Replay,PROFILES,queue_trade,simulate
from market_v13.research import prepare
from market_v11.fixtures import scenario
from quant_studio.multi_bot_v12 import reserved

class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.ctx=localcontext();self.ctx.__enter__().prec=50
    def tearDown(self):self.ctx.__exit__(None,None,None)
    def q(self,t,bid="100",ask="100.04",bid_qty="2",ask_qty="100"):
        return {"recv":t,"venue":t,"seq":1,"bids":[[bid,bid_qty]],"asks":[[ask,ask_qty]],"mid":(D(bid)+D(ask))/2}
    def quote(self,r,t,**kw):
        r.clock(t);r.quote("BTC/USD",self.q(t,**kw))
    def trade(self,r,t,qty,price="100",side="sell",seq=9):
        r.clock(t);r.trade("BTC/USD",{"event_ns":t,"seq":seq,"payload":{"side":side,"price":price,"qty":qty}})
    def ready(self,index=1):
        r=Replay(["BTC/USD"],PROFILES[index]);self.quote(r,NS)
        b=r.s["bots"]["btc-scalp"];r.signal(b,2)
        return r,b
    def test_queue_consumes_only_surplus(self):
        a,q=queue_trade(D(2),D(5),D(1),D(".25"));self.assertEqual((a,q),(D(1),D(0)))
        self.assertEqual(queue_trade(a,D(5),D(3),D(".25")),(D(0),D(".5")))
    def test_no_fill_before_latency(self):
        r,b=self.ready(0)
        self.quote(r,NS+100_000_000);self.assertEqual(b["entries"],0)
        self.quote(r,NS+250_000_000);self.assertEqual(b["entries"],1)
        self.assertEqual(reserved(r.s),0)
        self.assertLessEqual(D(b["basis"]),800)
    def test_priority_conflict_and_reserve(self):
        r,b=self.ready()
        low=r.s["bots"]["btc-range"];r.signal(low,2)
        self.assertEqual(reserved(r.s),800)
        self.assertEqual(low["refusals"],1)
        self.assertEqual(r.rows[-1]["reason"],"market_conflict")
        self.assertEqual(D(r.s["cash"]),10000)
    def test_queue_partial_and_no_cancellation_credit(self):
        r,b=self.ready()
        self.quote(r,NS+250_000_000)
        self.assertEqual(b["pending"]["phase"],"resting")
        self.quote(r,NS+500_000_000,bid_qty="1")
        self.assertEqual(D(b["pending"]["ahead"]),2)
        self.trade(r,NS+600_000_000,"1",price="100.04")
        self.trade(r,NS+700_000_000,"1",side="buy")
        self.assertEqual(D(b["pending"]["ahead"]),2)
        self.trade(r,NS+800_000_000,"1")
        self.assertEqual(D(b["pending"]["ahead"]),1)
        self.assertEqual(D(b["qty"]),0)
        self.trade(r,NS+900_000_000,"3")
        self.assertEqual(D(b["qty"]),D(".5"))
        self.assertEqual(b["partial_entries"],1)
        self.assertEqual(D(b["reserved"]),D("749.95"))
        self.assertEqual(D(r.s["cash"]),D("9949.95"))
        r.account()
    def test_expiry_and_inflight_cancel_fill(self):
        r,b=self.ready();self.quote(r,NS+250_000_000)
        for i in range(2,10):self.quote(r,i*NS)
        expiry=b["pending"]["expires"]
        self.trade(r,expiry+100_000_000,"3")
        self.assertIsNotNone(b["pending"]["cancel_due"])
        self.assertEqual(D(b["qty"]),D(".25"))
        self.quote(r,expiry+250_000_000)
        self.assertEqual(reserved(r.s),0)
        self.assertEqual(r.stats["expired"],1)
        self.trade(r,expiry+300_000_000,"100")
        self.assertEqual(D(b["qty"]),D(".25"))
    def test_post_only_rejects_crossing(self):
        r,b=self.ready();self.quote(r,NS+250_000_000,bid="99",ask="99.04")
        self.assertEqual(reserved(r.s),0)
        self.assertEqual(b["entries"],0)
        self.assertEqual(r.stats["cancelled"],1)
    def test_partial_exit_unresolved(self):
        r,b=self.ready(0);self.quote(r,NS+250_000_000)
        for i in range(2,9):self.quote(r,i*NS,bid_qty=".01")
        self.assertTrue(b["unresolved"]);self.assertTrue(r.s["global_halt"])
        self.assertGreater(D(b["qty"]),0)
        self.assertEqual(b["closed"],0)
    def test_stale_observation_freezes_position(self):
        r,b=self.ready(0);self.quote(r,NS+250_000_000)
        self.quote(r,6*NS)
        self.assertTrue(b["unresolved"]);self.assertTrue(r.s["global_halt"])
        self.assertEqual(r.s["global_reason"],"quote_silence")
    def test_insufficient_archive_rejected(self):
        with self.assertRaises(ValueError):prepare([scenario("BTC/USD",180)])
    def test_accounting_no_phantom_exit(self):
        r,b=self.ready(0);self.quote(r,NS+250_000_000)
        out=r.finish(2*NS)
        self.assertTrue(next(x for x in out["bots"] if x["id"]==b["id"])["unresolved"])
        self.assertEqual(D(out["equity"]),D(out["cash"])+D(out["marked_exposure"]))
        self.assertEqual(D(out["reserved"]),0)
