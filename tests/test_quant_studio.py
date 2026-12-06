import unittest
from quant_studio.indicators import INDICATORS,sma,ema,rsi,roc,bollinger,macd
from quant_studio.research import fixture, compare, holdout, report
from quant_studio.strategies import STRATEGIES

class QuantTests(unittest.TestCase):
    def test_sma(self): self.assertEqual(sma([1,2,3],2),[None,1.5,2.5])
    def test_ema(self): self.assertAlmostEqual(ema([1,2,3],2)[-1],2.5)
    def test_rsi(self):
        self.assertEqual(rsi([1]*20)[-1],50)
        self.assertEqual(rsi(list(range(1,21)))[-1],100)
        self.assertEqual(rsi(list(range(20,0,-1)))[-1],0)
    def test_roc(self): self.assertAlmostEqual(roc([1,2],1)[-1],100)
    def test_bands(self):
        b=bollinger([3]*20)
        self.assertEqual(b["upper"][-1],3)
    def test_macd(self): self.assertEqual(macd([3]*50)["histogram"][-1],0)
    def test_invalid(self):
        with self.assertRaises(ValueError): sma([1,float("nan")],2)
    def test_prefix_invariance(self):
        x=[v.close for v in fixture(80)]
        for f in INDICATORS.values():
            a,b=f(x[:60]),f(x)
            if isinstance(a,dict):
                for k in a: self.assertEqual(a[k],b[k][:60])
            else: self.assertEqual(a,b[:60])
    def test_strategies(self):
        c=fixture()
        r=compare(c)
        self.assertEqual(set(r),set(STRATEGIES))
        for k,v in r.items():
            self.assertGreaterEqual(v["cash"],-1e-8)
            self.assertGreaterEqual(v["position"],0)
            for o in v["orders"]: self.assertGreaterEqual(o["ts"],STRATEGIES[k].warmup*3600000)
    def test_order_prefix(self):
        c=fixture()
        a,b=compare(c[:150]),compare(c)
        for k in a: self.assertEqual(a[k]["orders"],[o for o in b[k]["orders"] if o["ts"]<=c[149].ts])
    def test_holdout(self):
        r=holdout(fixture())
        self.assertEqual(r["split"],252)
        self.assertEqual(set(r["holdout"]),set(STRATEGIES))
    def test_report(self):
        r=report()
        self.assertEqual(len(r["closes"]),360)
        self.assertEqual(len(r["indicators"]),6)
