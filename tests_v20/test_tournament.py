import unittest,math,tempfile,hashlib
from pathlib import Path
from market_v18.alpha import digest
from market_v20.rules import catalog,build,WARMUP
from market_v20.data import load,INTERVALS
from market_v20.tournament import *
def fixture():
    # Entirely fictional deterministic mixed paths, NOT market candles.
    return {s:[(1704067200+i*DAY,100+i*.05+math.sin(i/9+j)*4,105+i*.05+math.sin(i/9+j)*4,95+i*.05+math.sin(i/9+j)*4,100+i*.05+math.sin(i/9+j)*4+math.sin(i/4),10+math.sin(i/3)) for i in range(360)] for j,s in enumerate(SYMBOLS)}
def known_effect():
    # Deliberately impossible-to-infer-from-market fixture: a recurring dip
    # always recovers at a known next open. Exercises positive selection only.
    out={}
    for s in SYMBOLS:
        rows=[]; previous=100.
        for i in range(360):
            c=90. if i%5==0 else 100.
            o=previous
            rows.append((1704067200+i*DAY,o,max(o,c)+.2,min(o,c)-.2,c,10.))
            previous=c
        out[s]=rows
    return out

def review(s):
    return {"symbol":s,"venue":"fixture","quote":"EUR","interval_min":1440,"format":"canonical","source":"synthetic_fixture","scope":"private_offline_research","cost_eur":0,"sha256":"0"*64,"reviewed":True,"permission_ref":"fictional test"}
def spec(series):
    t=series["BTC"]
    return make_plan({s:review(s) for s in SYMBOLS},1440,t[50][0],t[150][0],t[-1][0]+DAY,120)
class Tests(unittest.TestCase):
    def test_catalog(self):
        c=catalog(); self.assertEqual(len(c),120);self.assertEqual(len({x["rule"] for x in c}),20)
        self.assertEqual(len({x["bot"] for x in c}),10)
    def test_causality(self):
        r=fixture()["BTC"]
        a=build(r[:100]);b=build(r[:101])
        self.assertEqual(a,{k:v[:100] for k,v in b.items()})
    def test_portfolio(self):
        r=fixture();sig={s:{"x":bytearray([3]*360)} for s in SYMBOLS}
        selection={str(i):"x" for i in range(10)}
        labels=regimes(r["BTC"],1440)
        a=simulate(r,sig,selection,50,100,(10,5),labels,capacity=10)
        b=simulate(r,sig,selection,50,100,(20,10),labels,capacity=10)
        self.assertGreaterEqual(a["min_cash_eur"],-1e-7)
        self.assertLessEqual(a["max_marked_exposure_pct"],100.000001)
        self.assertEqual(a["orders"],40)
        self.assertLess(b["ending_eur"],a["ending_eur"])
    def test_halt(self):
        r=fixture()
        for s in SYMBOLS:
            row=r[s][51];r[s][51]=(row[0],20,22,18,20,10)
        sig={s:{"x":bytearray([3]*360)} for s in SYMBOLS}
        a=simulate(r,sig,{"a":"x"},50,100,(10,5),regimes(r["BTC"],1440))
        self.assertTrue(a["risk_halted"]);self.assertEqual(a["orders"],4)
    def test_tournament(self):
        r=fixture();p=spec(r);a=run(p,digest(p),r,synthetic=True)
        self.assertEqual(len(a["development"]),120);self.assertLessEqual(len(a["selected"]),10)
        self.assertFalse(a["promotion_allowed"])
        self.assertEqual(a["source"],"synthetic_fixture")
        # Forward perturbation cannot alter the development ranking or selections.
        for s in SYMBOLS:
            for i in range(150,360):
                x=r[s][i];r[s][i]=(x[0],x[1]*2,x[2]*2,x[3]*2,x[4]*2,x[5])
        b=run(p,digest(p),r,synthetic=True)
        self.assertEqual(a["development"],b["development"]);self.assertEqual(a["selected"],b["selected"])
    def test_known_effect_forward(self):
        r=known_effect();p=spec(r);a=run(p,digest(p),r,synthetic=True)
        self.assertGreater(len(a["selected"]),0)
        self.assertEqual(len(a["selected"]),len(a["forward_selected_only"]))
        self.assertGreater(a["ensemble"]["normal"]["orders"],0)
        self.assertFalse(a["ensemble"]["gate"]["promotion_allowed"])
        self.assertEqual(a["ensemble"]["normal"]["daily_returns"] if "daily_returns" in a["ensemble"]["normal"] else [],[])
    def test_cost_plan_and_ranking(self):
        r=known_effect();ts=r["BTC"]
        p=make_plan({s:review(s) for s in SYMBOLS},1440,ts[50][0],ts[150][0],ts[-1][0]+DAY,120,cost_bps=(80,5),cost_reference="test assumption",additional_planned_trials=131)
        self.assertEqual(p["stress_cost_bps_per_side"],[160,10])
        self.assertEqual(p["multiplicity_budget"],382)
        a=run(p,digest(p),r,synthetic=True)
        self.assertIn("benchmark_normal",a)
        self.assertLess(a["benchmark_stress"]["ending_eur"],a["benchmark_normal"]["ending_eur"])
        self.assertEqual(a["development"],sorted(a["development"],key=lambda x:(not x["eligible"],-x["score"],x["id"])))
        self.assertTrue(a["forward_ranking_descriptive_only"])
        with self.assertRaises(ValueError): validate_plan({**p,"normal_cost_bps_per_side":[10,5]},digest(p))
        meta={s:{**review(s),"source":"operator_real_candidate"} for s in SYMBOLS}
        with self.assertRaises(ValueError):
            make_plan(meta,1440,ts[50][0],ts[150][0],ts[-1][0]+DAY,120)
    def test_native_intervals(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"native.csv"
            for interval in INTERVALS:
                ts=1704067200
                f.write_text(f"{ts},10,12,9,11,1,2\\n{ts+interval*60},11,12,10,11,1,2\\n".replace("\\n","\n"))
                m={**review("BTC"),"venue":"kraken","format":"kraken_ohlcvt","interval_min":interval,
                   "sha256":hashlib.sha256(f.read_bytes()).hexdigest()}
                self.assertEqual(len(load(f,m,"BTC",interval)),2)
    def test_rights_and_gaps(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"a.csv";f.write_text("timestamp,open,high,low,close,volume\n1704067200,10,11,9,10,1\n1704240000,10,11,9,10,1\n")
            m={**review("BTC"),"sha256":hashlib.sha256(f.read_bytes()).hexdigest()}
            with self.assertRaisesRegex(ValueError,"missing interval"): load(f,m,"BTC",1440)
            with self.assertRaisesRegex(ValueError,"record"): load(f,{**m,"reviewed":False},"BTC",1440)
    def test_plan(self):
        r=fixture();p=spec(r)
        with self.assertRaises(ValueError): validate_plan(p,"bad")
        self.assertEqual(INTERVALS,(1,5,15,60,240,1440))
        self.assertEqual(hac_p([0.]*180,5),1.)
if __name__=="__main__":unittest.main()
