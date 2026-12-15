"""Regression tests for classic backtest errors seen in public trading repos (audit 2026-12).

Each test pins one property of our engine so the error can never creep in:
same-bar signals, fills at the close the strategy just saw, future-dependent regime labels,
gap filling, selection on the reporting window, and latency fragility being hidden.
"""
import unittest
from market_v18.alpha import digest
from market_v20.rules import build,WARMUP
from market_v20.data import load
from market_v20.tournament import simulate,regimes,run,SYMBOLS,INITIAL
from market_v20.fixtures import fixture,known_effect,spec

def perturbed(rows,k):
    out=list(rows);t,o,h,l,c,v=out[k]
    out[k]=(t,o*3,h*3,l*3,c*3,v*7)
    return out

class SameBarTests(unittest.TestCase):
    def test_signal_at_bar_never_uses_that_bar(self):
        rows=fixture()["BTC"]
        base=build(rows)
        for k in (WARMUP+1,120,250,len(rows)-1):
            other=build(perturbed(rows,k))
            for key in base:
                self.assertEqual(base[key][:k+1],other[key][:k+1],f"{key} at bar {k}")
    def test_regime_label_at_bar_never_uses_that_bar(self):
        rows=fixture()["BTC"];base=regimes(rows,1440)
        for k in (30,120,250):
            self.assertEqual(base[:k+1],regimes(perturbed(rows,k),1440)[:k+1])

class FillPriceTests(unittest.TestCase):
    def test_entry_and_exit_fill_at_open_not_previous_close(self):
        r=fixture()
        for s in SYMBOLS:
            for i,f in ((60,2.),(61,3.)):
                t,o,h,l,c,v=r[s][i];r[s][i]=(t,o*f,h*f,l,c,v)
        sig={s:{"x":bytearray(len(r[s]))} for s in SYMBOLS}
        for s in SYMBOLS:sig[s]["x"][60]=1
        a=simulate(r,sig,{"a":"x"},50,100,(0,0),regimes(r["BTC"],1440))
        self.assertEqual(a["orders"],4)
        expected=sum(INITIAL/2*r[s][61][1]/r[s][60][1] for s in SYMBOLS)
        # Quantities are floored to 1e-8 like the robot's wallet: at most one unit of dust per leg.
        floor=sum(1e-8*abs(r[s][61][1]-r[s][60][1]) for s in SYMBOLS)+1e-9
        self.assertAlmostEqual(a["ending_eur"],expected,delta=floor)
        # Same trade valued at the previous close would differ: the open is really used.
        wrong=sum(INITIAL/2*r[s][61][1]/r[s][59][4] for s in SYMBOLS)
        self.assertNotAlmostEqual(a["ending_eur"],wrong,places=2)

class NoFillingTests(unittest.TestCase):
    def test_run_refuses_gaps_instead_of_filling(self):
        r=fixture();p=spec(r)
        for s in SYMBOLS:del r[s][200]
        with self.assertRaises(ValueError):run(p,digest(p),r,synthetic=True)
    def test_selection_ignores_reporting_window(self):
        r=known_effect();p=spec(r);a=run(p,digest(p),r,synthetic=True)
        split=r["BTC"].index(next(x for x in r["BTC"] if x[0]==p["split"]))
        for s in SYMBOLS:
            for i in range(split,len(r[s])):
                t,o,h,l,c,v=r[s][i];r[s][i]=(t,o*.5,h*.5,l*.5,c*.5,v)
        b=run(p,digest(p),r,synthetic=True)
        self.assertEqual(a["selected"],b["selected"]);self.assertEqual(a["development"],b["development"])

class LatencyStressTests(unittest.TestCase):
    def test_one_bar_delay_acts_one_bar_later(self):
        r=fixture();sig={s:{"x":bytearray(len(r[s]))} for s in SYMBOLS}
        for s in SYMBOLS:sig[s]["x"][60]=1
        labels=regimes(r["BTC"],1440)
        late=simulate(r,sig,{"a":"x"},50,100,(0,0),labels,delay=1)
        expected=sum(INITIAL/2*r[s][62][1]/r[s][61][1] for s in SYMBOLS)
        floor=sum(1e-8*abs(r[s][62][1]-r[s][61][1]) for s in SYMBOLS)+1e-9
        self.assertAlmostEqual(late["ending_eur"],expected,delta=floor)
        with self.assertRaises(ValueError):simulate(r,sig,{"a":"x"},50,100,(0,0),labels,delay=4)
        with self.assertRaises(ValueError):simulate(r,sig,{"benchmark":"buy_hold"},50,100,(0,0),labels,hold=True,delay=1)
    def test_latency_stress_is_reported_but_never_gates(self):
        r=known_effect();p=spec(r);a=run(p,digest(p),r,synthetic=True)
        self.assertEqual(a["engine"],"v20-tournament-6")
        rows=[*a["forward_selected_only"],a["ensemble"]]
        self.assertTrue(rows)
        for x in rows:
            lat=x["latency_stress"]
            self.assertTrue(lat["descriptive_only"]);self.assertIn("survives",lat)
            self.assertNotIn("latency",str(x["gate"]["reasons"]))
        self.assertFalse(a["promotion_allowed"]);self.assertFalse(a["live_orders"])

if __name__=="__main__":unittest.main()
