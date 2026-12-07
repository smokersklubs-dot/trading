import unittest
from market_v8.events import NS
from market_v14.policy import factory,validate,ident,filter_items,BASELINE,COUNT
from market_v14.lab import Evaluator,WINDOW_NAMES,metrics,check_forward
from market_v14.proposals import review,packet
from market_v9.journal import digest

class PolicyTests(unittest.TestCase):
    def test_complete_grid(self):
        rows=factory()
        self.assertEqual(len(rows),COUNT)
        self.assertEqual(len({ident(p) for p in rows}),192)
        self.assertIn(BASELINE,rows)
    def test_no_risk_parameter_or_bool(self):
        for p in (BASELINE|{"fee_bps":0},BASELINE|{"cooldown_s":True},BASELINE|{"scalp_min_score":99},BASELINE|{"group":"arbitrary"}):
            with self.assertRaises(ValueError):validate(p)
    def test_filter_causal(self):
        items=[(NS,"BTC/USD",1,"quote",{}),
               (2*NS,"BTC/USD",2,"signal",{"strategy":"scalp_v9","score":60}),
               (3*NS,"BTC/USD",3,"signal",{"strategy":"scalp_v9","score":80}),
               (4*NS,"ETH/USD",4,"signal",{"strategy":"trend_continuation","day_move_bps":20}),
               (20*NS,"BTC/USD",5,"signal",{"strategy":"scalp_v9","score":80})]
        p=BASELINE|{"cooldown_s":15,"scalp_min_score":55,"day_min_move_bps":30}
        out,seqs=filter_items(items,p)
        self.assertEqual([x[2] for x in out],[1,2,5])
        self.assertEqual(filter_items(items[:4],p)[0],out[:-1])
        self.assertEqual(len(seqs),2)
        self.assertEqual(filter_items(items,BASELINE)[0],items)
    def test_reserved_cannot_be_evaluated(self):
        request={"config":{"windows":[{"name":w,"start_ns":"0","end_ns":str(NS)} for w in WINDOW_NAMES]}}
        e=Evaluator(request,["BTC/USD"],{w:[] for w in WINDOW_NAMES[:3]})
        with self.assertRaisesRegex(ValueError,"Reserved"):e.evaluate("reserved_d",BASELINE)
        with self.assertRaises(ValueError):Evaluator(request,["BTC/USD"],{w:[] for w in WINDOW_NAMES})
    def test_gate_requires_closed_and_stress(self):
        m={"closed":0,"unresolved":1,"halted":False,"return_pct":1,"score":1}
        reasons=check_forward({"development_eligible":True},m,m,m)
        self.assertIn("insufficient_forward_closures",reasons)
        self.assertIn("forward_risk_or_unresolved",reasons)
        self.assertIn("stress_gate_failed",reasons)
        clean=m|{"closed":2,"unresolved":0}
        self.assertEqual(check_forward({"development_eligible":True},clean,clean,clean),[])
    def test_metrics_dont_reward_no_trades(self):
        r={"bots":[{"closed":0,"unresolved":False}],"return_pct":0,"max_drawdown_pct":0,
           "halted":False,"counts":{},"fees":"0"}
        self.assertEqual(metrics(r)["score"],-100)
    def report(self):
        req={"engine":"test","config":{},"inputs":[],"as_of_ns":"test"}
        return {**req,"id":digest(req),"mode":"offline_strategy_research","source":"synthetic_fixture",
            "development_top":[{"policy":BASELINE,"score":0,"development_eligible":True,"development":[]}],
            "walk_forward":[{"secret_test_marker":"must_not_export"}],"reserved_evaluated":False}
    def test_agent_packet_minimized_and_review(self):
        r=self.report();p=packet(r,"quant-researcher")
        self.assertEqual(p["scope"],"development_only_synthetic")
        self.assertNotIn("walk_forward",p);self.assertNotIn("inputs",p)
        proposal={"schema":1,"plan_id":r["id"],"policy":BASELINE,"rationale":"Research only"}
        check=review(proposal,r)
        self.assertFalse(check["execution_allowed"]);self.assertFalse(check["promotion_allowed"])
        self.assertEqual(check["status"],"human_review_required")
        for bad in (proposal|{"approved":True},proposal|{"plan_id":"0"*64},proposal|{"policy":BASELINE|{"risk":0}}):
            with self.assertRaises(ValueError):review(bad,r)
