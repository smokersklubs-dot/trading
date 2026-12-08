import copy,json,sqlite3,tempfile,unittest
from pathlib import Path
from decimal import Decimal as D, localcontext
from market_v20.paper_stream import Stream,demo_config,fixture_events,stream_config,validate,MAX_QUOTE_AGE

class StreamTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.c=demo_config();self.events=list(fixture_events())
    def tearDown(self):self.tmp.cleanup()
    def apply(self,p,start,end):
        for e in self.events[start:end]:self.assertEqual(p.consume(e),"accepted")
    def test_end_to_end_and_restart(self):
        with Stream(self.root/"one.db",self.c) as p:
            self.apply(p,0,300);a=p.report();self.assertEqual(p.verify(),300)
            self.assertGreater(a["orders"],4)
            self.assertEqual(a["orders"],a["event_counts"]["paper_fill"])
            with localcontext() as ctx:
                ctx.prec=50
                self.assertEqual(D(a["net_pnl_eur"]),D(a["realized_eur"])+D(a["unrealized_eur"]))
            self.assertGreaterEqual(D(a["cash_eur"]),0)
            self.assertFalse(a["live_orders"]);self.assertFalse(a["promotion_allowed"])
            self.assertFalse(a["fault"])
            for raw, in p.db.execute("SELECT output FROM observations"):
                for r in json.loads(raw):
                    if r["kind"]=="paper_fill":self.assertGreater(r["quote_observed_s"],r["intent_observed_s"])
        with Stream(self.root/"split.db",self.c) as p:self.apply(p,0,133)
        with Stream(self.root/"split.db",self.c) as p:
            self.assertEqual(p.consume(self.events[132]),"duplicate")
            self.apply(p,133,300);self.assertEqual(a,p.report())
    def test_causal_and_depth(self):
        with Stream(self.root/"depth.db",self.c) as p:
            # 49th completed candle produces a decision but no fill.
            self.apply(p,0,97)
            a=p.report();self.assertEqual(a["orders"],0);self.assertTrue(a["pending"])
            q=copy.deepcopy(self.events[97])
            for v in q["payload"].values():v["ask_qty"]=.000001
            self.assertEqual(p.consume(q),"accepted")
            b=p.report();self.assertEqual(b["orders"],0);self.assertFalse(b["positions"])
            self.assertGreater(b["event_counts"]["refusal"],0)
    def test_conflicting_duplicate_latches(self):
        with Stream(self.root/"dup.db",self.c) as p:
            self.apply(p,0,98);a=p.report()
            e=copy.deepcopy(self.events[97]);e["payload"]["BTC"]["ask_qty"]+=1
            self.assertEqual(p.consume(e),"faulted");b=p.report()
            self.assertTrue(b["fault"]);self.assertTrue(b["halted"])
            self.assertEqual(a["orders"],b["orders"]);self.assertEqual(a["positions"],b["positions"])
        with Stream(self.root/"dup.db",self.c) as p:
            self.assertTrue(p.report()["fault"])
            with self.assertRaisesRegex(ValueError,"latched"):p.consume(self.events[98])
    def test_stale_preserves_exposure(self):
        with Stream(self.root/"stale.db",self.c) as p:
            self.apply(p,0,98);a=p.report();self.assertTrue(a["positions"])
            e={"source":"synthetic_fixture","seq":99,"observed_s":a["last_quote_s"]+MAX_QUOTE_AGE+1,"kind":"heartbeat","payload":{}}
            self.assertEqual(p.consume(e),"faulted");b=p.report()
            self.assertEqual(b["fault"],"stale_quote");self.assertTrue(b["marks_stale"])
            self.assertEqual(a["positions"],b["positions"]);self.assertEqual(a["orders"],b["orders"])
    def test_manual_halt_then_later_exit(self):
        with Stream(self.root/"halt.db",self.c) as p:
            self.apply(p,0,98);a=p.report();self.assertTrue(a["positions"])
            t=a["last_quote_s"]+1
            e={"source":"synthetic_fixture","seq":99,"observed_s":t,"kind":"halt","payload":{}}
            self.assertEqual(p.consume(e),"accepted");b=p.report();self.assertEqual(a["orders"],b["orders"])
            q=copy.deepcopy(self.events[97]);q["seq"]=100;q["observed_s"]=t+1
            self.assertEqual(p.consume(q),"accepted");r=p.report()
            self.assertTrue(r["halted"]);self.assertFalse(r["positions"])
            self.assertGreater(r["orders"],b["orders"])
    def test_gap_and_external_input(self):
        with Stream(self.root/"gap.db",self.c) as p:
            self.assertEqual(p.consume(self.events[1]),"faulted")
            self.assertEqual(p.report()["observations"],0)
        with Stream(self.root/"external.db",self.c) as p:
            e={**self.events[0],"source":"market_live"}
            self.assertEqual(p.consume(e),"faulted");self.assertEqual(p.report()["orders"],0)
    def test_rollback_and_integrity(self):
        with Stream(self.root/"rollback.db",self.c) as p:
            a=p.report()
            p.db.execute("CREATE TRIGGER fail_insert BEFORE INSERT ON observations BEGIN SELECT RAISE(ABORT,'test'); END")
            with self.assertRaises(sqlite3.IntegrityError):p.consume(self.events[0])
            self.assertEqual(a,p.report());p.db.execute("DROP TRIGGER fail_insert")
            self.apply(p,0,5)
            original=p.db.execute("SELECT output FROM observations WHERE seq=2").fetchone()[0]
            self.assertTrue(json.loads(original))
            p.db.execute("UPDATE observations SET output='[]' WHERE seq=2")
            with self.assertRaisesRegex(ValueError,"digest"):p.verify()
    def test_no_observations_and_fences(self):
        with Stream(self.root/"empty.db",self.c) as p:
            self.assertIsNone(p.report()["net_pnl_eur"])
        with self.assertRaises(ValueError):validate({**self.c,"live_orders":True})
if __name__=="__main__":unittest.main()
