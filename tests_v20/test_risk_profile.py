"""Risk profile (campaign 2): trend filter on entries and risk-sized stops, fixed in the plan hash."""
import unittest
from decimal import Decimal as D
from market_v18.alpha import digest
from market_v20.tournament import (simulate,regimes,run,make_plan,validate_plan,trend_filter,average_range,
                                   risk_inputs,SYMBOLS,INITIAL,DAY,ATR_BARS)
from market_v20.fixtures import fixture,known_effect,review

PROFILE={"trend_days":20,"risk_bps":50,"stop_atr_x10":20}

def flat(n=120,price=100.,spread=1.):
    return {s:[(1704067200+i*DAY,price,price+spread,price-spread,price,10.) for i in range(n)] for s in SYMBOLS}
def edit(r,i,**kw):
    for s in SYMBOLS:
        t,o,h,l,c,v=r[s][i];o=kw.get("o",o);l=kw.get("l",l);h=kw.get("h",max(h,o));c=kw.get("c",c)
        r[s][i]=(t,o,h,min(l,o,c),c,v)
def entry(r,at=60,exit_at=None):
    sig={s:{"x":bytearray(len(r[s]))} for s in SYMBOLS}
    for s in SYMBOLS:
        for i in range(at,exit_at or len(r[s])):sig[s]["x"][i]=2 if i>at else 1  # enter once, then hold
    return sig
def risk(r,bps=50,x10=20):
    return {"risk_bps":bps,"stop_atr_x10":x10,"range":{s:average_range(r[s]) for s in SYMBOLS}}

class CausalityTests(unittest.TestCase):
    def test_filter_and_range_at_bar_never_use_that_bar(self):
        rows=fixture()["BTC"]
        for k in (40,200,359):
            t,o,h,l,c,v=rows[k];other=list(rows);other[k]=(t,o*3,h*9,l/3,c*3,v)
            self.assertEqual(trend_filter(rows,20)[:k+1],trend_filter(other,20)[:k+1])
            self.assertEqual(average_range(rows)[:k+1],average_range(other)[:k+1])
    def test_filter_compares_last_close_with_prior_mean(self):
        rows=[(i*DAY,1.,1.,1.,c,1.) for i,c in enumerate([1,1,1,1,5,1,1])]
        self.assertEqual(list(trend_filter(rows,4)),[0,0,0,0,0,1,0])
        self.assertEqual(average_range(flat()["BTC"])[:ATR_BARS],[None]*ATR_BARS)

class StopAndSizingTests(unittest.TestCase):
    def test_trend_filter_blocks_entries_only(self):
        r=flat();labels=regimes(r["BTC"],1440);off={s:bytearray(len(r[s])) for s in SYMBOLS}
        a=simulate(r,entry(r),{"a":"x"},50,100,(0,0),labels,trend=off)
        self.assertEqual(a["orders"],0)
        on={s:bytearray([0]*61+[1]*59) for s in SYMBOLS};on["BTC"][60]=1;on["ETH"][60]=1
        for s in SYMBOLS:
            for i in range(61,120):on[s][i]=0
        b=simulate(r,entry(r),{"a":"x"},50,100,(0,0),labels,trend=on)
        self.assertEqual(b["orders"],4)  # entered at 60, held although the filter turns off, closed at the end
    def test_position_is_sized_so_the_stop_loses_the_risk_budget(self):
        r=flat();edit(r,70,l=90.)        # range 2, stop 4 below 100 -> 96; bar 70 trades through it
        a=simulate(r,entry(r),{"a":"x"},50,100,(0,0),regimes(r["BTC"],1440),risk=risk(r))
        self.assertEqual((a["orders"],a["stop_exits"]),(4,2))
        # 0.5% of 10 000 = 50 EUR per position; 50/4 = 12.5 units; loss 12.5*4 = 50 each
        self.assertEqual(D(a["ledger_exact"]["ending_eur"]),D(INITIAL)-100)
    def test_gap_below_the_stop_fills_at_the_open_not_at_the_stop(self):
        r=flat();edit(r,70,o=80.,l=79.,c=80.)
        for i in range(71,120):edit(r,i,o=80.,l=79.,c=80.)
        a=simulate(r,entry(r,exit_at=70),{"a":"x"},50,100,(0,0),regimes(r["BTC"],1440),risk=risk(r))
        self.assertEqual(a["stop_exits"],0)  # the exit signal sells at the open first...
        b=simulate(r,entry(r),{"a":"x"},50,100,(0,0),regimes(r["BTC"],1440),risk=risk(r))
        self.assertEqual(b["stop_exits"],2)  # ...and a held position is stopped at the gap open
        first=D(INITIAL)-2*D("12.5")*20
        self.assertEqual(D(b["ledger_exact"]["ending_eur"]),first)  # loss 20 per unit, not the planned 4
    def test_stop_touched_on_the_entry_bar_counts_as_stopped(self):
        r=flat();edit(r,60,l=95.)
        a=simulate(r,entry(r,exit_at=61),{"a":"x"},50,100,(0,0),regimes(r["BTC"],1440),risk=risk(r))
        self.assertEqual(a["stop_exits"],2);self.assertEqual(D(a["ledger_exact"]["ending_eur"]),D(INITIAL)-100)
    def test_size_is_capped_by_the_slot_budget_and_warmup_refuses_entry(self):
        r=flat(spread=.0001)             # tiny range: risk sizing would exceed the 5 000 EUR slot
        a=simulate(r,entry(r,exit_at=61),{"a":"x"},50,100,(0,0),regimes(r["BTC"],1440),risk=risk(r))
        self.assertGreaterEqual(a["min_cash_eur"],0)
        none={"risk_bps":50,"stop_atr_x10":20,"range":{s:[None]*len(r[s]) for s in SYMBOLS}}
        self.assertEqual(simulate(r,entry(r),{"a":"x"},50,100,(0,0),regimes(r["BTC"],1440),risk=none)["orders"],0)
    def test_benchmark_takes_no_profile(self):
        r=flat()
        with self.assertRaises(ValueError):
            simulate(r,entry(r),{"benchmark":"buy_hold"},50,100,(0,0),regimes(r["BTC"],1440),hold=True,risk=risk(r))

class PlanTests(unittest.TestCase):
    def plan(self,r,profile=PROFILE):
        t=r["BTC"]
        return make_plan({s:review(s) for s in SYMBOLS},1440,t[50][0],t[150][0],t[-1][0]+DAY,120,profile=profile)
    def test_profile_is_part_of_the_plan_hash_and_validated(self):
        r=known_effect();a=self.plan(r);b=self.plan(r,None)
        self.assertNotEqual(digest(a),digest(b));self.assertIsNone(b["risk_profile"])
        self.assertEqual(a["risk_profile"],{**PROFILE,"atr_bars":ATR_BARS})
        self.assertEqual(validate_plan(a,digest(a)),a)
        tampered={**a,"risk_profile":{**a["risk_profile"],"risk_bps":200}}
        with self.assertRaises(ValueError):validate_plan(tampered,digest(a))
        for bad in ({"trend_days":20},{**PROFILE,"risk_bps":5},{**PROFILE,"trend_days":True},{**PROFILE,"extra":1}):
            with self.assertRaises(ValueError):self.plan(r,bad)
    def test_run_with_profile_is_fenced_and_needs_trend_warmup(self):
        r=known_effect();p=self.plan(r);a=run(p,digest(p),r,synthetic=True)
        self.assertEqual(a["plan"]["risk_profile"]["trend_days"],20)
        self.assertFalse(a["promotion_allowed"]);self.assertFalse(a["execution_allowed"])
        self.assertTrue(all("stop_exits" in x["stress"] for x in a["development"]))
        long=self.plan(r,{**PROFILE,"trend_days":60})   # start is bar 50: not enough history for 60 days
        with self.assertRaises(ValueError):run(long,digest(long),r,synthetic=True)
    def test_risk_inputs_are_none_for_legacy_plans(self):
        self.assertEqual(risk_inputs(fixture(),None,1440),(None,None))

if __name__=="__main__":unittest.main()
