import unittest
from dataclasses import replace
from quant_studio.advanced import fixture
from quant_studio.walkforward import evaluate,walkforward,compile_blocks
from quant_studio.lab import flat

ENTRY={"mode":"all","rules":[["close",">",0],["RSI",">=",0]]}
EXIT={"mode":"any","rules":[["close","<",0],["RSI",">",80]]}
class V5Tests(unittest.TestCase):
    def test_blocks(self):
        r=evaluate(fixture(100),ENTRY,EXIT)
        self.assertGreaterEqual(r["cash"],0)
        self.assertTrue(all(o["ts"]>=15*3600000 for o in r["orders"]))
    def test_bad_block(self):
        with self.assertRaises(ValueError): compile_blocks(flat(fixture(50)),{"mode":"all","rules":[]})
    def test_isolation(self):
        b=fixture(270)
        a=walkforward(b,ENTRY,EXIT)
        changed=b[:180]+[replace(v,open=v.open*2,high=v.high*2,low=v.low*2,close=v.close*2) for v in b[180:]]
        z=walkforward(changed,ENTRY,EXIT)
        self.assertEqual(a["folds"][0]["candidates"],z["folds"][0]["candidates"])
        self.assertEqual(a["folds"][0]["selected"],z["folds"][0]["selected"])
    def test_chronological(self):
        r=walkforward(fixture(360),ENTRY,EXIT)
        self.assertEqual(len(r["folds"]),2)
        for f in r["folds"]: self.assertLess(f["train_last"],f["test_first"])
        self.assertLess(r["folds"][0]["test_last"],r["folds"][1]["test_first"])
