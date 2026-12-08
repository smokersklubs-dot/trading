import unittest,tempfile,gzip,hashlib,csv
from pathlib import Path
from market_v8.events import NS
from market_v17.flow import Flow
from market_v17.sources import TRADE,read_sample,sha
from market_v17.fixtures import frames
from market_v17.learning import evaluate,features
T=1701000000*NS
def e(seq,kind,payload,t=T,market="spot"):
    return {"source":"synthetic_fixture","venue":"SIM","instrument":"BTC","market":market,"unit":"base","kind":kind,
            "seq":seq,"event_ns":t,"recv_ns":t,"payload":payload}
class FlowTests(unittest.TestCase):
    def test_cvd_footprint_unknown_and_staleness(self):
        f=Flow()
        f.consume(e(1,"book",{"bids":[["99.99","3"]],"asks":[["100.01","1"]]}))
        for i,side in enumerate(("buy","sell","unknown"),2):
            f.consume(e(i,"trade",{"side":side,"price":"100","qty":str(i)},T+i))
        r=f.snapshot(T+4)
        self.assertEqual(r["cvd"],"-1");self.assertEqual(r["unknown_qty"],"4")
        self.assertEqual(r["book"]["imbalance"],.5)
        self.assertEqual(r["footprint"][0]["delta"],"-1")
        self.assertIsNone(r["liquidations"]);self.assertIsNone(r["derivative"])
        r=f.snapshot(T+6*NS);self.assertIsNone(r["book"]);self.assertEqual(r["trade_count"],0)
        self.assertEqual(r["cvd"],"-1")
        with self.assertRaises(ValueError):f.snapshot(T+4)
    def test_book_rejects_bad_depth(self):
        f=Flow()
        with self.assertRaises(ValueError):f.consume(e(1,"book",{"bids":[["101","1"]],"asks":[["100","1"]]}))
    def test_derivative_observations(self):
        f=Flow()
        p={"open_interest":"100","funding_rate":"-0.0001","funding_ns":T+NS,"mark_price":"101","index_price":"100","predicted_funding_rate":None}
        f.consume(e(1,"derivative",p,market="perpetual"))
        f.consume(e(2,"derivative",p|{"open_interest":"110"},T+1,market="perpetual"))
        f.consume(e(3,"liquidation",{"side":"sell","price":"100","qty":"2"},T+2,market="perpetual"))
        r=f.snapshot(T+2)
        self.assertEqual(r["derivative"]["oi_change_pct"],10)
        self.assertEqual(r["derivative"]["mark_index_basis_bps"],100)
        self.assertEqual(r["liquidations"]["observed_long"],"2")
    def test_free_sample_hash_and_day(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.csv.gz";ts=1701388800000000 # 2023-12-01 UTC
            with gzip.open(p,"wt",newline="") as f:
                w=csv.writer(f);w.writerow(TRADE);w.writerow(["sim","BTCUSD",ts,ts+1000,"1","buy","100.00","0.1"])
            meta={"provider":"tardis_free_sample","dataset":"trades","day":"2023-12-01","venue":"sim","instrument":"BTCUSD",
                  "market":"spot","quantity_unit":"base","cost_eur":0,"file_sha256":sha(p),"scope":"private_offline_research",
                  "permission_ref":"fictional test only","reviewed":True}
            rows=list(read_sample(p,meta));self.assertEqual(len(rows),1);self.assertEqual(rows[0]["event_ns"],ts*1000)
            for x in (meta|{"cost_eur":1},meta|{"day":"2023-12-02"},meta|{"file_sha256":"0"*64}):
                with self.assertRaises(ValueError):list(read_sample(p,x))
    def test_fixture_prefix(self):
        self.assertEqual(list(frames(30)),list(frames(40))[:30])
class RiverTests(unittest.TestCase):
    def test_delayed_labels_and_reserved_fence(self):
        data=list(frames(100));r,rows=evaluate(data,development=60,stop=100)
        self.assertEqual(len(r["models"]),4)
        self.assertTrue(all(int(x["label_observed_ns"])-int(x["prediction_ns"])==NS for x in rows))
        self.assertTrue(all(x["execution_allowed"] is False for x in rows))
        self.assertEqual(len({x["labels"] for x in r["models"]}),1)
        self.assertFalse(r["promotion_allowed"])
        with self.assertRaisesRegex(ValueError,"Reserved"):evaluate(data,development=60,stop=99)
