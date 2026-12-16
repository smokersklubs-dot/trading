"""Alert register (audit item 12): alerts recorded from completed bars, graded later, never an order."""
import json,tempfile,unittest
from pathlib import Path
from market_v20 import alerts as al
from market_v20.rules import build
from market_v20.tournament import SYMBOLS,DAY,trend_filter,average_range
from market_v20.fixtures import fixture,known_effect

PROFILE={"trend_days":20,"risk_bps":50,"stop_atr_x10":20}
WL=al.watchlist({"trend":"momentum:8","range":"oversold_bounce:8","mean_reversion":"rsi_reversion:8"},PROFILE,1440)

def alert(rows,i,distance=4.):
    return {"id":"a%d"%i,"rule":"momentum:8","symbol":"BTC","interval_min":1440,"action_ts":rows[i][0],"stop_distance":distance}
def bars(prices,low=None):
    return [(1704067200+i*DAY,p,p+1,(low or {}).get(i,p-1),p,10.) for i,p in enumerate(prices)]

class ScanTests(unittest.TestCase):
    def test_scan_matches_the_tournament_inputs_bar_for_bar(self):
        r=known_effect();found=0
        sig={s:build(r[s]) for s in SYMBOLS}
        for i in range(60,200):
            got={(a["rule"],a["symbol"]):a for a in al.scan({s:r[s][:i] for s in SYMBOLS},WL)}
            for s in SYMBOLS:
                width=average_range(r[s])[i]
                for ident in WL["selection"].values():
                    expected=bool(sig[s][ident][i]&1) and bool(trend_filter(r[s],20)[i]) and width>0
                    self.assertEqual((ident,s) in got,expected,(i,ident,s))
                    if expected:
                        a=got[(ident,s)];found+=1
                        self.assertEqual(a["action_ts"],r[s][i][0]);self.assertEqual(a["reference_close"],r[s][i-1][4])
                        self.assertAlmostEqual(a["stop_distance"],2*width)
        self.assertGreater(found,0)
    def test_scan_never_reads_past_the_last_completed_bar_and_is_fenced(self):
        r=fixture();a=al.scan({s:r[s][:120] for s in SYMBOLS},WL)
        changed={s:r[s][:120]+[(t,o*5,h*5,l*5,c*5,v) for t,o,h,l,c,v in r[s][120:140]] for s in SYMBOLS}
        self.assertEqual(al.scan({s:changed[s][:120] for s in SYMBOLS},WL),a)
        for x in a:
            self.assertFalse(x["validated"]);self.assertFalse(x["execution_allowed"]);self.assertFalse(x["live_orders"])
            self.assertNotIn("qty",x);self.assertNotIn("order",json.dumps(x).replace("live_orders",""))
    def test_no_repeat_inside_the_longest_horizon_and_gaps_refused(self):
        r=known_effect()
        i=next(i for i in range(60,200) if al.scan({s:r[s][:i] for s in SYMBOLS},WL))
        first=al.scan({s:r[s][:i] for s in SYMBOLS},WL)
        again={**first[0],"action_ts":first[0]["action_ts"]-5*DAY}
        later=al.scan({s:r[s][:i] for s in SYMBOLS},WL,[again])
        self.assertNotIn((first[0]["rule"],first[0]["symbol"]),{(a["rule"],a["symbol"]) for a in later})
        old={**first[0],"action_ts":first[0]["action_ts"]-10*DAY}
        self.assertEqual(len(al.scan({s:r[s][:i] for s in SYMBOLS},WL,[old])),len(first))
        broken={s:r[s][:40]+r[s][41:i] for s in SYMBOLS}
        with self.assertRaises(ValueError):al.scan(broken,WL)
    def test_watchlist_is_validated_and_never_a_promotion(self):
        self.assertFalse(WL["validated"]);self.assertFalse(WL["promotion_allowed"])
        for bad in ({"trend":"rsi_reversion:8"},{"trend":"momentum:9"},{"x":"nope:8"},{}):
            with self.assertRaises(ValueError):al.watchlist(bad,PROFILE,1440)
        with self.assertRaises(ValueError):al.watchlist({"trend":"momentum:8"},None,1440)

class GradeTests(unittest.TestCase):
    def test_hit_miss_neutral_use_entry_open_cost_and_stop(self):
        rows=bars([100,100,101,102,103]);a=alert(rows,1)
        g=al.grade(a,rows,3)
        self.assertEqual((g["status"],g["outcome"],g["entry_open"]),("completed","hit",100));self.assertAlmostEqual(g["return_pct"],2.)
        self.assertEqual(al.grade(a,bars([100,100,100.2,100.1,100.2]),3)["outcome"],"neutral")   # inside the cost band
        self.assertEqual(al.grade(a,bars([100,100,99,98,97.5]),3)["outcome"],"miss")
        stopped=al.grade(a,bars([100,100,101,105,110],low={2:95}),3)                       # stop at 96 touched, then recovers
        self.assertEqual((stopped["outcome"],stopped["stop_touched"]),("miss",True))
    def test_missing_evidence_is_unable_never_zero(self):
        rows=bars([100,100,101,102,103]);a=alert(rows,3)
        for got,reason in ((al.grade(a,rows,3),"insufficient_forward_bars"),
                           (al.grade(a,rows[:3],1),"action_bar_not_yet_available"),
                           (al.grade(a,rows[:3]+rows[4:],1),"missing_action_bar"),
                           (al.grade(alert(rows,1),rows[:2]+rows[3:],3),"gap_in_forward_bars")):
            self.assertEqual((got["status"],got["reason"]),("unable",reason));self.assertNotIn("return_pct",got)
        with self.assertRaises(ValueError):al.grade(a,rows,2)
    def test_scorecard_flags_small_samples_and_counts_pending(self):
        rows=bars([100]+[100+i for i in range(40)])
        alerts=[alert(rows,i) for i in range(1,4)]
        out=al.grade_all(alerts,{"BTC":rows})
        self.assertEqual(len(out),12);self.assertEqual(al.grade_all(alerts,{"BTC":rows},out),[])
        s=al.scorecard(alerts,out[:5])
        self.assertEqual(s["pending_grades"],7);self.assertFalse(s["validated"])
        self.assertTrue(all(not r["conclusive"] and r["graded"]<al.MIN_SAMPLE for r in s["rows"]))
        self.assertEqual(al.scorecard(alerts,[])["rows"],[])

class RegisterTests(unittest.TestCase):
    def test_update_is_append_only_and_idempotent(self):
        r=known_effect()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);total=0
            for i in range(60,110):
                out=al.update(root,{s:r[s][:i] for s in SYMBOLS},WL);total+=len(out["new_alerts"])
                self.assertEqual(al.update(root,{s:r[s][:i] for s in SYMBOLS},WL)["new_alerts"],[])
            stored=al.read_lines(root/"alerts.jsonl");grades=al.read_lines(root/"outcomes.jsonl")
            self.assertEqual(len(stored),total);self.assertGreater(total,0);self.assertGreater(len(grades),0)
            self.assertEqual(len({a["id"] for a in stored}),total)
            self.assertEqual(len({(g["alert_id"],g["horizon_bars"]) for g in grades}),len(grades))
    def test_register_must_be_outside_the_repository(self):
        repo=Path(al.__file__).resolve().parents[1]
        with self.assertRaises(ValueError):al.update(repo/"tests_v20",fixture(),WL)

if __name__=="__main__":unittest.main()
