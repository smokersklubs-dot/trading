import unittest
from decimal import Decimal as D
from market_v8.events import NS
from market_v11.features import ObservedBars,decisions,PERIODS,build
from market_v11.portfolio import simulate,compare,INITIAL
from market_v11.fixtures import scenario,START

class FeatureTests(unittest.TestCase):
    def test_closed_bar_no_lookahead(self):
        b=ObservedBars(0)
        for i in range(0,60,2):
            b.advance(i*NS);b.trade(i*NS,D(100+i),D("0.1"))
        self.assertTrue(b.advance(60*NS))
        self.assertEqual(b.closed[60][-1]["close"],158)
        self.assertEqual(b.closed[60][-1]["volume"],3)
        b.trade(60*NS,D(999),D(1))
        self.assertEqual(b.closed[60][-1]["close"],158)
        self.assertIsNone(b.context())
        b.advance(180*NS)
        self.assertEqual(len(b.closed[60]),0)
    def test_silence_resets_history(self):
        b=ObservedBars(0)
        for i in range(0,62,2):
            b.advance(i*NS);b.trade(i*NS,D(100),D(1))
        self.assertEqual(len(b.closed[60]),1)
        b.trade(70*NS,D(100),D(1))
        self.assertEqual(len(b.closed[60]),0)
    def test_library(self):
        r={str(p):0.2 for p in PERIODS}
        c={"returns_pct":r,"last_1m_pct":.2,"range_position":.8,"regime":"uptrend"}
        self.assertEqual(decisions(c)[0],["trend_continuation"])
        self.assertEqual(decisions(c|{"regime":"range","range_position":.2})[0],["range_reversion"])
        self.assertEqual(decisions(c|{"returns_pct":r|{"300":-.2},"regime":"downtrend"})[0],["reversal_research"])
        self.assertEqual(decisions(None),([],"warming_up"))
    def test_insufficient_4h(self):
        r=compare(scenario("BTC/USD",180))
        self.assertTrue(r["complete"])
        self.assertEqual(r["portfolios"],[])
        self.assertEqual(r["reason"],"insufficient_four_hour_context")
        self.assertTrue(all(x["context"] is None for x in r["contexts"]))

class PortfolioTests(unittest.TestCase):
    def q(self,i,bid="99.95",ask="100.05",depth="100",start=0):
        t=start+i*NS
        return {"recv":t,"venue":t,"seq":i*2+1,"bids":[[bid,depth]],"asks":[[ask,depth]],"mid":(D(bid)+D(ask))/2}
    def s(self,t,seq=2):
        return {"strategy":"scalp_v9","observed_ns":str(t),"seq":seq}
    def test_sequential_and_latency(self):
        quotes=[self.q(i) for i in range(12)]
        signals=[self.s(100_000_000),self.s(2*NS+100_000_000,6)]
        r=simulate(quotes,signals,"scalp_v9",0,12*NS)
        self.assertEqual(r["entries"],1)
        self.assertEqual(r["closed"],1)
        self.assertEqual(r["refusals"]["portfolio_busy"],1)
        self.assertEqual(D(r["position_qty"]),0)
        fills=[x for x in r["rows"] if x["kind"].endswith("_fill")]
        self.assertEqual([int(x["observed_ns"]) for x in fills],[NS,7*NS])
        self.assertTrue(all(int(x["observed_ns"])>=int(x["decision_ns"])+250_000_000 for x in fills))
        self.assertLess(D(r["equity"]),INITIAL)
        self.assertEqual(D(r["equity"]),D(r["cash"]))
        self.assertGreater(D(r["fees"]),0)
    def test_partial_exit_unresolved(self):
        quotes=[self.q(i,depth=".1" if i>=7 else "100") for i in range(12)]
        r=simulate(quotes,[self.s(100_000_000)],"scalp_v9",0,12*NS)
        self.assertEqual(r["partial_exits"],1);self.assertEqual(r["closed"],0)
        self.assertTrue(r["unresolved"] and r["halted"])
        self.assertGreater(D(r["position_qty"]),0)
        self.assertAlmostEqual(float(r["equity"]),10000+float(r["realized_pnl"])+float(r["unrealized_pnl"]),places=8)
    def test_risk_halt(self):
        quotes=[self.q(i,"49.95","50.05") if i>=2 else self.q(i) for i in range(8)]
        r=simulate(quotes,[self.s(100_000_000),self.s(5*NS+100_000_000,12)],"scalp_v9",0,8*NS)
        self.assertTrue(r["halted"]);self.assertEqual(r["halt_reason"],"drawdown")
        self.assertEqual(r["entries"],1);self.assertEqual(r["closed"],1)
        self.assertGreaterEqual(r["max_drawdown_pct"],5)
        self.assertEqual(r["refusals"]["portfolio_halted"],1)
    def test_quote_gap_halt(self):
        quotes=[self.q(0),self.q(1),self.q(10),self.q(11)]
        r=simulate(quotes,[self.s(100_000_000)],"scalp_v9",0,12*NS)
        self.assertTrue(r["unresolved"] and r["halted"])
        self.assertEqual(r["halt_reason"],"quote_silence")
        self.assertEqual(r["exit_fills"],0)
    def test_utc_cutoff(self):
        start=86400*NS-8*NS
        r=simulate([self.q(i,start=start) for i in range(8)],[self.s(start+100_000_000)],"scalp_v9",start,start+8*NS)
        self.assertEqual(r["entries"],0)
        self.assertEqual(r["refusals"]["utc_session_cutoff"],1)
    def test_end_not_liquidated(self):
        r=simulate([self.q(0),self.q(1),self.q(2)],[self.s(100_000_000)],"scalp_v9",0,3*NS)
        self.assertTrue(r["unresolved"])
        self.assertEqual(r["closed"],0)
        self.assertGreater(D(r["position_qty"]),0)
