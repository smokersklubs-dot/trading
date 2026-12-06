import unittest,tempfile,csv
from pathlib import Path
from dataclasses import replace
from quant_studio.advanced import fixture
from quant_studio.data_center import archive,load_archive,load_maketo
from quant_studio.factory import proposals,farm,validate_proposal
from quant_studio.lab import flat
from quant_studio.portfolio import intelligence,simulate_portfolio,stress,replay

class V6Tests(unittest.TestCase):
    def test_archive(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"input.csv"
            with p.open("w",newline="") as f:
                w=csv.writer(f);w.writerow(["ts","open","high","low","close","volume"])
                for b in fixture(30): w.writerow([b.ts,b.open,b.high,b.low,b.close,b.volume])
            m=archive(p,Path(d)/"archive","fixture","test",3600000,"USD","DEMO")
            b,meta=load_archive(Path(d)/"archive",m["id"])
            self.assertEqual(len(b),30);self.assertEqual(m,meta)
            (Path(d)/"archive"/(m["id"]+".csv")).write_text(p.read_text()+"\n")
            with self.assertRaises(ValueError): load_archive(Path(d)/"archive",m["id"])
    def test_maketo_no_volume(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"sample.csv";p.write_text("date,open_usd,high_usd,low_usd,close_usd\n2022-01-01,10,12,9,11\n2022-01-02,11,13,10,12\n")
            b,m=load_maketo(p,"2022-01-01","2022-01-03")
            self.assertEqual(len(b),2);self.assertFalse(hasattr(b[0],"volume"))
            with self.assertRaises(ValueError): load_maketo(p,"2022-01-01","2022-01-04")
    def test_factory(self):
        c=proposals(24);self.assertEqual(len(c),24);self.assertEqual(len({x["id"] for x in c}),24)
        with self.assertRaises(ValueError): proposals(25)
    def test_invalid_candidate(self):
        c=proposals(1)[0];c["entry"]["rules"][0][0]="unknown"
        with self.assertRaises(ValueError): validate_proposal(c,flat(fixture(50)))
    def test_farm_parallel(self):
        b=fixture(270);c=proposals(2)
        self.assertEqual(farm(b,c,workers=1),farm(b,c,workers=2))
    def test_portfolio(self):
        b=fixture(60);d={"a":b,"b":b}
        r=simulate_portfolio(d,{"a":.25,"b":.25},3600000,fee=0,slippage=0)
        self.assertAlmostEqual(r["cash"],5000)
        self.assertAlmostEqual(r["equity"],5000+5000*b[-1].close/b[0].open)
        self.assertAlmostEqual(stress(d,r,{"a":-1,"b":-1})["equity_after_shock"],5000)
        self.assertAlmostEqual(intelligence(d,3600000)["correlation"]["a"]["b"],1)
    def test_alignment(self):
        b=fixture(30)
        with self.assertRaises(ValueError): intelligence({"a":b,"b":b[1:]},3600000)
    def test_replay(self):
        b=fixture(30);r=list(replay(b,3600000,3,2))
        self.assertEqual([x["index"] for x in r],[3,4]);self.assertEqual(r[0]["available_at"],b[3].ts+3600000)
