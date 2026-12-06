import unittest
from paper_engine import Candle, simulate

def candles(prices):
    return [Candle(i*3600000,p,p) for i,p in enumerate(prices)]

class EngineTests(unittest.TestCase):
    def test_next_bar(self):
        r=simulate(candles([1,2,3,4,5]),fast=1,slow=2)
        self.assertEqual(r["orders"][0]["ts"],2*3600000)
        self.assertGreater(r["fees"],0)
        self.assertGreaterEqual(r["cash"],0)
    def test_gap(self):
        with self.assertRaises(ValueError):
            simulate([Candle(0,1,1),Candle(3600000,1,1),Candle(10800000,1,1)],fast=1,slow=2)
    def test_invalid_price(self):
        with self.assertRaises(ValueError):
            simulate(candles([1,2,float("nan")]),fast=1,slow=2)
    def test_drawdown(self):
        r=simulate(candles([1,2,3,.1,.1,.1]),fast=1,slow=2)
        self.assertTrue(r["halted"])
        self.assertEqual(r["position"],0)
    def test_determinism(self):
        c=candles(list(range(1,40)))
        self.assertEqual(simulate(c),simulate(c))
    def test_no_signal(self):
        r=simulate(candles([10]*30))
        self.assertEqual(r["orders"],[])
        self.assertEqual(r["equity"],10000)
if __name__=="__main__":
    unittest.main()
