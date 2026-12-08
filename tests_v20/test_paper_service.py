import json,os,subprocess,sys,tempfile,time,unittest
from pathlib import Path
from market_v20.paper_service import atomic_report,publish,serve
from market_v20.paper_stream import Stream,demo_config,fixture_events
from quant_studio.paper_v20_api import read_status

class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name);self.state=self.root/"state";self.reports=self.root/"reports"
        self.state.mkdir(mode=0o700);self.reports.mkdir()
    def tearDown(self):self.tmp.cleanup()
    def test_missing_and_invalid(self):
        self.assertEqual(read_status(None)["heartbeat"],"not_started")
        self.assertEqual(read_status(self.reports)["heartbeat"],"not_started")
        atomic_report(self.reports,{"source":"market_live"})
        self.assertEqual(read_status(self.reports)["heartbeat"],"invalid")
    def test_report_and_stale(self):
        with Stream(self.state/"session.db",demo_config()) as s:
            for e in list(fixture_events())[:120]:s.consume(e)
            r=publish(self.reports,s,"running",time.monotonic())
            self.assertGreater(r["report"]["orders"],0);self.assertTrue(r["report"]["recent"])
        now=int(r["published_ns"])
        a=read_status(self.reports,now);self.assertEqual(a["heartbeat"],"fresh")
        self.assertEqual(a["snapshot"]["report"]["journal_head"],r["report"]["journal_head"])
        b=read_status(self.reports,now+13000000000);self.assertEqual(b["heartbeat"],"stale");self.assertIsNone(b["snapshot"])
        r["report"]["live_orders"]=True;atomic_report(self.reports,r)
        self.assertEqual(read_status(self.reports,now)["heartbeat"],"invalid")
    def test_replay_service_and_reopen(self):
        self.assertEqual(serve(self.state,self.reports,10,True),0)
        a=read_status(self.reports);self.assertEqual(a["heartbeat"],"fresh")
        r=a["snapshot"]["report"];self.assertEqual(r["observations"],300);self.assertGreater(r["orders"],4)
        self.assertFalse(r["live_orders"]);self.assertEqual(a["snapshot"]["status"],"completed")
        self.assertEqual(serve(self.state,self.reports,10,True),0)
        self.assertEqual(r,read_status(self.reports)["snapshot"]["report"])
    def test_idle_heartbeat_and_stop(self):
        # Complete replay once. Run real subprocess for idle heartbeat/termination.
        self.assertEqual(serve(self.state,self.reports,10,True),0)
        p=subprocess.Popen([sys.executable,"-m","market_v20.paper_service","--state",str(self.state),"--reports",str(self.reports),"--confirm-synthetic"],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        try:
            t0=time.monotonic();first=None;latest=None
            while time.monotonic()-t0<10:
                a=read_status(self.reports)
                if a["heartbeat"]=="fresh" and a["snapshot"]["status"]=="completed":
                    r=a["snapshot"]
                    if first is None:first=r
                    elif int(r["published_ns"])>int(first["published_ns"]) and r["process_elapsed_s"]>=2:
                        latest=r;break
                if p.poll() is not None:self.fail("Service exited")
                time.sleep(.15)
            self.assertIsNotNone(latest)
            self.assertEqual(first["report"],latest["report"])
            p.terminate();self.assertEqual(p.wait(timeout=8),0)
            self.assertEqual(read_status(self.reports)["snapshot"]["status"],"stopped")
        finally:
            if p.poll() is None:p.kill();p.wait()
            p.stderr.close()
if __name__=="__main__":unittest.main()
