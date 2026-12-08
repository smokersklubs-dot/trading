import unittest
from decimal import Decimal as D,localcontext
from market_v8.events import NS
from market_v9.fixtures import scenario
from market_v10.replay import timeline,episode,research,statistics,sweep,next_quote,PROFILES

class V10Tests(unittest.TestCase):
    def test_microstructure_causal_prefix(self):
        e=scenario("BTC/USD","rebound")
        full=timeline(e)["candidates"]
        self.assertTrue(full)
        for k in (130,165,180):
            short=timeline(e[:k])["candidates"]
            self.assertEqual(short,[x for x in full if x["seq"]<=k])
        for x in full:
            self.assertIn("signed_trade_imbalance_5s",x["microstructure"])
            self.assertIn("microprice",x["microstructure"])
    def test_falling_and_gap(self):
        self.assertEqual(research(scenario("ETH/USD","fall"))["tested"],0)
        r=research(scenario("BTC/USD","gap"))
        self.assertFalse(r["complete"]);self.assertEqual(r["rows"],[])
    def test_depth_sweep(self):
        with localcontext() as ctx:
            ctx.prec=50
            r=sweep([["100","1"],["101","2"]],D("1"),"BUY",PROFILES[1],D("100"))
            self.assertEqual(r["qty"],D(".75"))
            self.assertEqual(r["remaining"],D(".25"))
            self.assertLessEqual(r["gross"]+r["fee"],D("100"))
            self.assertEqual(len(r["levels"]),2)
    def quote(self,t,bid="99.95",ask="100.05",depth="10"):
        return {"recv":t,"venue":t-1_000_000,"seq":1,"bids":[[bid,depth]],"asks":[[ask,depth]],"mid":(D(bid)+D(ask))/2}
    def candidate(self):
        return {"seq":1,"observed_ns":str(NS),"score":50,"microstructure":{"mid":"100"}}
    def test_latency_boundary_and_no_future_fill(self):
        quotes=[self.quote(NS+100_000_000),self.quote(NS+250_000_000)]
        q,reason=next_quote(quotes,[q["recv"] for q in quotes],NS,250,10*NS)
        self.assertIsNone(reason);self.assertEqual(q["recv"],NS+250_000_000)
        q,reason=next_quote(quotes[:1],[quotes[0]["recv"]],NS,250,10*NS)
        self.assertIsNone(q);self.assertEqual(reason,"no_later_book_observation")
    def test_round_trip_costs(self):
        q1=self.quote(NS+250_000_000)
        q2=self.quote(7*NS,"101.95","102.05")
        row=episode(self.candidate(),[q1,q2],[q1["recv"],q2["recv"]],9*NS,PROFILES[1])
        self.assertEqual(row["status"],"closed");self.assertTrue(row["cost_reconciliation"])
        self.assertGreater(D(row["net_pnl"]),0)
        self.assertGreater(D(row["total_fees"]),0)
        self.assertGreater(D(row["spread_depth_cost"]),0)
        self.assertGreater(D(row["slippage_cost"]),0)
        self.assertLessEqual(D(row["entry_cost"]),100)
        self.assertEqual(D(row["remaining_qty"]),0)
    def test_unresolved_exit(self):
        q1=self.quote(NS+250_000_000);q2=self.quote(7*NS,depth=".1")
        row=episode(self.candidate(),[q1,q2],[q1["recv"],q2["recv"]],9*NS,PROFILES[1])
        self.assertEqual(row["status"],"open_unresolved")
        self.assertEqual(row["reason"],"partial_or_zero_exit_liquidity")
        self.assertGreater(D(row["remaining_qty"]),0)
        self.assertIsNone(row["net_pnl"])
        row=episode(self.candidate(),[q1],[q1["recv"]],9*NS,PROFILES[1])
        self.assertEqual(row["status"],"open_unresolved");self.assertIsNone(row["net_return_pct"])
    def test_wide_entry_and_missing_timestamp(self):
        q=self.quote(NS+250_000_000,"99","101")
        r=episode(self.candidate(),[q],[q["recv"]],9*NS,PROFILES[1])
        self.assertEqual(r["reason"],"entry_spread_too_wide")
        q["venue"]=None
        r=episode(self.candidate(),[q],[q["recv"]],9*NS,PROFILES[1])
        self.assertEqual(r["reason"],"missing_venue_timestamp")
    def test_profiles_and_no_portfolio_claim(self):
        r=research(scenario("BTC/USD","rebound"))
        self.assertEqual(r["tested"],8);self.assertEqual(len(r["rows"]),24)
        self.assertTrue(all(x["execution_allowed"] is False for x in r["rows"]))
        for p in statistics(r["rows"]):
            self.assertEqual(p["trials"],p["closed"]+p["refused"]+p["unresolved"])
            self.assertEqual(p["trials"],8)
            self.assertNotIn("portfolio_return",p)
