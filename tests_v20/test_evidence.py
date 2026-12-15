"""Run card and resampling columns (audit 2026-12, item 7): reproducible, descriptive only."""
import math,random,unittest
from market_v18.alpha import digest
from market_v20 import evidence as ev
from market_v20.tournament import run,ENGINE,ACCOUNTING,SYMBOLS
from market_v20.fixtures import known_effect,spec

class ResamplingTests(unittest.TestCase):
    def test_sign_flip_detects_positive_mean_and_not_noise(self):
        r=random.Random(1)
        strong=[.01+r.gauss(0,.005) for _ in range(200)]
        noise=[r.gauss(0,.01) for _ in range(200)]
        noise=[x-sum(noise)/200 for x in noise]  # exact zero mean
        self.assertLess(ev.sign_flip_p(strong,ev.rng("p","a")),.01)
        self.assertEqual(ev.sign_flip_p([-x for x in strong],ev.rng("p","b")),1.)
        self.assertGreater(ev.sign_flip_p([x+1e-6 for x in noise],ev.rng("p","c")),.2)
        self.assertIsNone(ev.sign_flip_p(strong[:29],ev.rng("p","d")))  # too short: undefined, not 0

    def test_bootstrap_interval_brackets_point_and_is_undefined_without_variance(self):
        r=random.Random(2);x=[.002+r.gauss(0,.01) for _ in range(250)]
        b=ev.block_bootstrap_sharpe(x,ev.rng("p","s"))
        self.assertLessEqual(b["low"],b["point"]);self.assertLessEqual(b["point"],b["high"])
        self.assertAlmostEqual(b["point"],ev.sharpe(x))
        self.assertIsNone(ev.block_bootstrap_sharpe([.01]*100,ev.rng("p","s")))

    def test_resampling_rejects_unaligned_series(self):
        with self.assertRaises(ValueError):ev.resampling("p","x",[0.]*40,[0.]*39,10)

class RunCardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=known_effect();cls.plan=spec(cls.rows);cls.id=digest(cls.plan)
        cls.a=run(cls.plan,cls.id,cls.rows,synthetic=True)

    def test_card_pins_plan_inputs_and_code(self):
        c=self.a["run_card"]
        self.assertEqual((c["engine"],c["accounting"],c["plan_id"]),(ENGINE,ACCOUNTING,self.id))
        self.assertEqual(set(c["inputs"]),set(SYMBOLS))
        self.assertEqual(len(c["code_sha256"]),64);self.assertTrue(c["deterministic"])
        changed={s:list(r) for s,r in self.rows.items()}
        t,o,h,l,cl,v=changed["ETH"][10];changed["ETH"][10]=(t,o,h,l,cl,v+1)
        b=run(self.plan,self.id,changed,synthetic=True)["run_card"]
        self.assertEqual(b["inputs"]["BTC"],c["inputs"]["BTC"])
        self.assertNotEqual(b["inputs"]["ETH"]["rows_sha256"],c["inputs"]["ETH"]["rows_sha256"])

    def test_same_plan_and_inputs_give_identical_evidence(self):
        b=run(self.plan,self.id,self.rows,synthetic=True)
        self.assertEqual(b["run_card"],self.a["run_card"])
        self.assertEqual(b["ensemble"]["resampling"],self.a["ensemble"]["resampling"])
        self.assertEqual([x["resampling"] for x in b["forward_selected_only"]],[x["resampling"] for x in self.a["forward_selected_only"]])

    def test_columns_are_descriptive_and_never_gate(self):
        rows=self.a["forward_selected_only"]+[self.a["ensemble"]]
        self.assertTrue(self.a["forward_selected_only"])
        for x in rows:
            r=x["resampling"]
            self.assertTrue(r["descriptive_only"])
            for k in ("sign_flip_p_cash","sign_flip_p_buy_hold"):
                if r[k] is not None:
                    self.assertTrue(0<r[k]<=1)
                    self.assertGreaterEqual(r[k+"_budget_adjusted"],r[k])
            self.assertNotIn("sign_flip",str(x["gate"]));self.assertNotIn("bootstrap",str(x["gate"]))
        self.assertFalse(self.a["promotion_allowed"]);self.assertFalse(self.a["execution_allowed"])

if __name__=="__main__":unittest.main()
