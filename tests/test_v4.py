import unittest,tempfile,csv
from dataclasses import replace
from pathlib import Path
from quant_studio.advanced import features,fixture,validate
from quant_studio.history import load_csv
from quant_studio.lab import ranking,run,optimize,CATALOG,flat,compile_rules,regimes
from quant_studio.agents import diagnostics

class V4Tests(unittest.TestCase):
    def test_feature_count_and_prefix(self):
        b=fixture(90);a=features(b[:60]);f=features(b)
        self.assertEqual(len(f),30)
        for k,v in a.items():
            if isinstance(v,dict):
                for n,x in v.items(): self.assertEqual(x,f[k][n][:60])
            else: self.assertEqual(v,f[k][:60])
    def test_invalid_bar(self):
        b=fixture(30); b[3]=replace(b[3],high=0)
        with self.assertRaises(ValueError): validate(b,3600000)
    def test_reference_values(self):
        b=[replace(x,open=100,close=100,high=101,low=99,volume=10) for x in fixture(50)]
        f=features(b)
        self.assertEqual(f["ATR"][-1],2)
        self.assertEqual(f["RollingVWAP"][-1],100)
        self.assertEqual(f["OBV"][-1],0)
        self.assertEqual(f["MFI"][-1],50)
    def test_catalog(self):
        r=ranking(fixture(100))
        self.assertEqual(len(r),20)
        self.assertEqual(len({x["id"] for x in r}),20)
    def test_custom_rule(self):
        b=fixture(100)
        r=run(b,entry=("close",">",0),exit=("close","<",0))
        self.assertEqual(r["orders"][0]["ts"],b[1].ts)
        self.assertGreaterEqual(r["cash"],0)
    def test_rule_validation(self):
        d=flat(fixture(40))
        with self.assertRaises(ValueError): compile_rules(d,("bad",">",0),("close","<",0))
    def test_optimize_holdout_isolation(self):
        b=fixture(180); e,x=CATALOG["zscore_reversion"]
        a=optimize(b,e,x); changed=b[:126]+[replace(v,open=v.open*2,high=v.high*2,low=v.low*2,close=v.close*2) for v in b[126:]]
        z=optimize(changed,e,x)
        self.assertEqual(a["development"],z["development"])
        self.assertEqual(a["selected"],z["selected"])
    def test_regime_prefix(self):
        b=fixture(100)
        self.assertEqual(regimes(b[:60])["labels"],regimes(b)["labels"][:60])
    def test_csv(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"data.csv"
            with p.open("w",newline="") as f:
                w=csv.writer(f);w.writerow(["ts","open","high","low","close","volume"])
                for b in fixture(40): w.writerow([b.ts,b.open,b.high,b.low,b.close,b.volume])
            bars,meta=load_csv(p,"synthetic test")
            self.assertEqual(len(bars),40);self.assertEqual(len(meta["sha256"]),64)
    def test_diagnostics(self):
        r=ranking(fixture(80));d=diagnostics(r,{"source":"fixture"})
        self.assertEqual(d["type"],"deterministic_diagnostics")
