import unittest
from dataclasses import replace
from quant_studio.advanced import fixture
from quant_studio.os_portfolio import rebalance
from quant_studio.paper_stream import Session,step
from quant_studio.os_queue import prepare,execute,fingerprint
from paper_engine import Candle,simulate

class V7Tests(unittest.TestCase):
    def test_portfolio(self):
        bars=fixture(100);data={"a":bars,"b":bars}
        r=rebalance(data,{"a":.25,"b":.25},3600000,every=10)
        self.assertGreaterEqual(r["cash"],-1e-8)
        self.assertGreater(r["fees"],0)
        self.assertGreater(len(r["orders"]),2)
    def test_stream_equivalence(self):
        bars=fixture(120);s=Session()
        for b in bars: frame=step(s,b,b.ts+3600000)
        ref=simulate([Candle(b.ts,b.open,b.close) for b in bars])
        self.assertAlmostEqual(frame["equity"],ref["equity"])
        self.assertEqual(len(s.orders),len(ref["orders"]))
    def test_duplicate_and_stale(self):
        b=fixture(2);s=Session();step(s,b[0],3600000)
        with self.assertRaises(ValueError):step(s,b[0],3600000)
        self.assertTrue(s.halted)
        s=Session()
        with self.assertRaises(ValueError):step(s,b[0],4*3600000,live=True)
        self.assertTrue(s.halted)
    def test_unclosed(self):
        s=Session();b=fixture(1)[0]
        with self.assertRaises(ValueError):step(s,b,0)
        self.assertEqual(s.last_ts,None)
    def test_queue_fingerprint(self):
        b=fixture(270);m={"interval_ms":3600000,"source":"fixture"}
        q={"dataset":"demo","entry":{"mode":"all","rules":[["close",">",0]]},"exit":{"mode":"all","rules":[["close","<",0]]}}
        payload=prepare(b,m,q)
        self.assertEqual(payload["data_sha256"],fingerprint(b))
        self.assertEqual(len(execute(b,m,payload)["result"]["folds"]),1)
        changed=list(b);changed[-1]=replace(b[-1],volume=b[-1].volume+1)
        with self.assertRaises(ValueError):execute(changed,m,payload)
