import copy
import unittest
from unittest.mock import patch
from market_v18 import alpha as a

class AlphaTests(unittest.TestCase):
    def setUp(self):
        self.spec=a.plan("2024-01-01",180,["momentum:01"],120)

    def test_catalog(self):
        rows=a.catalog()
        self.assertEqual(len(rows),120)
        self.assertEqual(len({x["family"] for x in rows}),12)
        self.assertEqual(len({x["id"] for x in rows}),120)
        self.assertTrue(all(not x["execution_allowed"] for x in rows))

    def test_plan_and_proposal(self):
        r={"schema":1,"plan_id":a.digest(self.spec),"candidate":"momentum:01","rationale":"Synthetic research."}
        self.assertEqual(a.proposal(self.spec,r)["status"],"human_review_required")
        for change in ({"candidate":"momentum:02"},{"code":"print(1)"},{"schema":True},{"plan_id":"wrong"}):
            with self.assertRaises(ValueError):
                a.proposal(self.spec,{**r,**change})
        with self.assertRaises(ValueError):
            a.validate_plan({**self.spec,"promotion_allowed":True})
        with self.assertRaises(ValueError):
            a.plan("2024-01-01",180,["momentum:01"],1)

    def test_demo(self):
        report=a.demo()
        r={x["candidate"]:x for x in report["results"]}
        self.assertEqual(r["momentum:01"]["screen_result"],"synthetic_screen_pass")
        self.assertEqual(r["mean_reversion:01"]["screen_result"],"rejected")
        self.assertIn("nonpositive_net_or_cost_stress",r["volume_breakout:01"]["reasons"])
        self.assertFalse(report["promotion_allowed"])
        self.assertFalse(report["independent_review_completed"])

    def test_reject_real_and_unapproved(self):
        for source in ("real","reviewed_market"):
            with self.assertRaises(ValueError):
                a.screen(self.spec,a.digest(self.spec),{"source":source,"rows":[]})
        with self.assertRaises(ValueError):
            a.screen(self.spec,"bad",{"source":"synthetic_fixture","rows":[]})

    def test_incomplete_coverage(self):
        with self.assertRaises(ValueError):
            a.screen(self.spec,a.digest(self.spec),{"source":"synthetic_fixture","rows":[]})

    def test_bad_values_and_degenerate(self):
        for bad in (True,float("nan"),float("inf"),"0.1",-2):
            with self.assertRaises(ValueError):
                a.scalar(bad)
        self.assertEqual(a.bootstrap_p([.1]*180,5),1)
        self.assertEqual(a.bootstrap_p([-.1]*180,5),1)

    def test_drawdown(self):
        m=a.metrics([.1,-.2,.1])
        self.assertAlmostEqual(m["max_drawdown_pct"],20)

if __name__=="__main__":
    unittest.main()
