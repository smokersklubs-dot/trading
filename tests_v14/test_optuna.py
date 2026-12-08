"""Actual Optuna grid enumeration; no expensive archive fixture needed here."""
import unittest
from market_v14.lab import run_grid,analyze_prepared,WINDOW_NAMES
from market_v14.policy import COUNT,BASELINE
class FakeEvaluator:
    def __init__(self):self.access=[]
    def evaluate(self,w,p):
        self.access.append(w)
        return {"score":float(p["cooldown_s"]),"reasons":[],"closed":2,"return_pct":0.1,"drawdown_pct":0}
class OptunaTests(unittest.TestCase):
    def test_grid_full_coverage_and_no_future(self):
        e=FakeEvaluator()
        best,rows,top=run_grid(e,["development_a"],"fold_1")
        self.assertEqual(len(rows),COUNT)
        self.assertEqual(set(e.access),{"development_a"})
        self.assertEqual(best["policy"]["cooldown_s"],180)
        self.assertEqual(len(top),10)
        other,rows2,_=run_grid(FakeEvaluator(),["development_a"],"fold_1")
        self.assertEqual(best,other);self.assertEqual(rows,rows2)
    def test_wrong_approval(self):
        with self.assertRaisesRegex(ValueError,"approval"):
            analyze_prepared({"engine":"test"},[],{},"0"*64)
