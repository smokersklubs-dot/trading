import unittest
from decimal import Decimal as D
from quant_studio.paper_f07 import new_state,apply_event,advance,control,demo_event,HOUR,QUOTE_AGE

class PaperF07Tests(unittest.TestCase):
    def warmed(self):
        s=new_state()
        s,_=advance(s,39) # 20th closed candle, pending buy, quote not received
        self.assertEqual(s["pending"]["side"],"BUY")
        self.assertEqual(s["fills"],0)
        return s
    def test_fill_requires_later_observation(self):
        s=self.warmed();t=s["pending"]["observed_at"]
        same={"kind":"quote","ts":t,"bid":"100","ask":"100.01"}
        s,e=apply_event(s,same,t)
        self.assertNotIn("fill",e);self.assertEqual(s["fills"],0)
        s,e=apply_event(s,same|{"ts":t+1},t+1)
        self.assertEqual(e["fill"]["side"],"BUY")
        self.assertGreater(D(s["qty"]),0);self.assertGreaterEqual(D(s["cash"]),0)
        self.assertLessEqual(D(s["cost_basis"]),D("1000"))
    def test_determinism(self):
        a,_=advance(new_state(),40)
        b,_=advance(new_state(),20);b,_=advance(b,20)
        self.assertEqual(a,b);self.assertEqual(a["fills"],1)
    def test_stale_quote(self):
        s=self.warmed();e,t=demo_event(s["cursor"])
        s,d=apply_event(s,e,t+QUOTE_AGE+1)
        self.assertEqual(s["reason"],"stale_quote");self.assertIsNone(s["pending"]);self.assertNotIn("fill",d)
    def test_gap_duplicate(self):
        s,_=advance(new_state(),2);e,t=demo_event(0)
        s,_=apply_event(s,e,t+1000)
        self.assertEqual(s["status"],"halted")
        self.assertEqual(s["reason"],"candle_gap_or_duplicate")
    def test_future_and_invalid(self):
        for e,t in [({"kind":"bar","ts":0,"close":"100"},HOUR-1),
                    ({"kind":"quote","ts":10,"bid":"NaN","ask":"1"},10),
                    ({"kind":"quote","ts":11,"bid":"1","ask":"1"},10)]:
            s,d=apply_event(new_state(),e,t)
            self.assertEqual(s["reason"],"invalid_event");self.assertNotIn("fill",d)
    def test_watchdog(self):
        s,_=advance(new_state(),2)
        s,_=apply_event(s,{"kind":"watchdog"},s["last_quote_ts"]+QUOTE_AGE+1)
        self.assertEqual(s["reason"],"quote_timeout")
    def test_drawdown_latch(self):
        s,_=advance(new_state(),40);t=s["last_quote_ts"]+1
        qty=s["qty"]
        s,e=apply_event(s,{"kind":"quote","ts":t,"bid":"1","ask":"1.001"},t)
        self.assertEqual(s["reason"],"drawdown_limit");self.assertEqual(s["qty"],qty)
        self.assertNotIn("fill",e)
        with self.assertRaises(ValueError):control(s,"resume")
    def test_pause_resume_stop(self):
        s=self.warmed();s,_=control(s,"pause")
        self.assertIsNone(s["pending"])
        with self.assertRaises(ValueError):advance(s,1)
        s,_=control(s,"resume");s,_=advance(s,1);self.assertEqual(s["fills"],0)
        s,_=control(s,"stop")
        self.assertEqual(s["reason"],"operator_kill_switch")
        with self.assertRaises(ValueError):advance(s,1)
    def test_exposure_limit(self):
        s,_=advance(new_state(),40);t=s["last_quote_ts"]+1
        s,e=apply_event(s,{"kind":"quote","ts":t,"bid":"200","ask":"200.02"},t)
        self.assertEqual(s["reason"],"marked_exposure_limit");self.assertNotIn("fill",e)
    def test_stale_fault_control(self):
        s=self.warmed();s,e=control(s,"test_stale")
        self.assertEqual(s["status"],"halted");self.assertIsNone(s["pending"])
        self.assertEqual(s["fills"],0)
