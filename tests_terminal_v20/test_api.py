import asyncio,json,os,tempfile,unittest
from pathlib import Path
from fastapi import FastAPI,HTTPException,Depends,Request
from quant_studio import tournament_v20_api as t
from quant_studio import reports_api as rep

def auth(request:Request):
    if request.headers.get("x-test-auth")!="ok": raise HTTPException(401,"Unauthorized")

def app():
    a=FastAPI();t.install_tournament_v20(a,auth);rep.install_reports(a,auth);return a

def call(a,path,authorized=True):
    headers=[(b"x-test-auth",b"ok")] if authorized else []
    scope={"type":"http","asgi":{"version":"3.0"},"http_version":"1.1","method":"GET","scheme":"http","path":path,
           "raw_path":path.encode(),"query_string":b"","headers":headers,"client":("127.0.0.1",1),"server":("127.0.0.1",8000)}
    out={"body":b""}
    async def receive(): return {"type":"http.request","body":b"","more_body":False}
    async def send(m):
        if m["type"]=="http.response.start": out["status"]=m["status"]
        elif m["type"]=="http.response.body": out["body"]+=m.get("body",b"")
    asyncio.run(a(scope,receive,send))
    return out["status"],json.loads(out["body"] or b"null")

class TournamentApiTests(unittest.TestCase):
    def setUp(self): os.environ.pop("V20_RESULTS_DIR",None);os.environ.pop("REPORT_SNAPSHOTS",None)
    def test_auth_required(self):
        a=app()
        for p in ("/api/tournament-v20/results","/api/tournament-v20/results/demo-effect","/api/reports/meta","/api/reports/daily/2026-12-07"):
            self.assertEqual(call(a,p,False)[0],401,p)
    def test_demo_listing_and_summary(self):
        a=app();s,b=call(a,"/api/tournament-v20/results")
        self.assertEqual(s,200);self.assertEqual({x["id"] for x in b["results"]},{"demo-effect","demo-mixed"})
        self.assertFalse(b["execution_allowed"]);self.assertFalse(b["private_dir_configured"])
        s,r=call(a,"/api/tournament-v20/results/demo-effect")
        self.assertEqual(s,200);self.assertTrue(r["synthetic"]);self.assertEqual(r["candidates"],120)
        self.assertEqual(len(r["forward"]),len(r["selected"]));self.assertEqual(r["ensemble"]["gate"]["status"],"rejected")
        self.assertFalse(r["promotion_allowed"]);self.assertFalse(r["live_orders"])
        self.assertIn("sharpe_annualized",r["forward"][0]["stress"])
        json.dumps(r,allow_nan=False)  # no NaN/inf can reach the browser
    def test_demo_curve_matches_ensemble_ending(self):
        from quant_studio.tournament_v20_api import curve
        s,r=call(app(),"/api/tournament-v20/results/demo-effect");c=r["equity_curve_stress"]
        self.assertEqual(c["ensemble"][0],10000.0)
        self.assertAlmostEqual(c["ensemble"][-1],10000*(1+r["ensemble"]["stress"]["return_pct"]/100),delta=0.02)
        self.assertAlmostEqual(c["benchmark"][-1],10000*(1+r["benchmark_stress"]["return_pct"]/100),delta=0.02)
        self.assertIsNone(curve(None));self.assertIsNone(curve({"ensemble":[1.0],"benchmark":[1.0,2.0]}))
        self.assertIsNone(curve({"ensemble":[1.0,float("nan")],"benchmark":[1.0,2.0]}))

    def test_unknown_and_traversal_ids(self):
        a=app()
        for ident in ("nope","private-..","..%2F..%2Fetc","private-x"):
            self.assertEqual(call(a,"/api/tournament-v20/results/"+ident)[0],404,ident)
    def test_private_results_validated(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["V20_RESULTS_DIR"]=d
            good=t.demo("demo-mixed")
            Path(d,"run1.json").write_text(json.dumps({**good,"source":"operator_reviewed_local_not_independently_verified"}))
            Path(d,"unsafe.json").write_text(json.dumps({**good,"execution_allowed":True}))
            Path(d,"bad name.json").write_text("{}")
            a=app();s,b=call(a,"/api/tournament-v20/results")
            ids={x["id"] for x in b["results"]}
            self.assertIn("private-run1",ids);self.assertIn("private-unsafe",ids);self.assertNotIn("private-bad name",ids)
            s,r=call(a,"/api/tournament-v20/results/private-run1");self.assertEqual(s,200);self.assertFalse(r["synthetic"])
            self.assertEqual(call(a,"/api/tournament-v20/results/private-unsafe")[0],409)
        os.environ.pop("V20_RESULTS_DIR")

class ReportsApiTests(unittest.TestCase):
    def setUp(self): os.environ.pop("REPORT_SNAPSHOTS",None)
    def test_demo_report(self):
        a=app();s,m=call(a,"/api/reports/meta");self.assertEqual(m["origin"],"demo")
        s,r=call(a,f"/api/reports/daily/{m['default_day']}")
        self.assertEqual(s,200);self.assertEqual(r["source"],"synthetic_fixture");self.assertEqual(r["data_status"],"partial")
        self.assertIsNotNone(r["period_pnl_eur"]);self.assertIn("# Daily report",r["markdown"])
    def test_no_data_day_is_not_zero(self):
        s,r=call(app(),"/api/reports/daily/2020-01-01")
        self.assertEqual(s,200);self.assertEqual(r["data_status"],"no_data");self.assertIsNone(r["period_pnl_eur"])
    def test_invalid_inputs(self):
        a=app()
        for p in ("/api/reports/yearly/2026-12-07","/api/reports/daily/2026-13-01","/api/reports/daily/..%2Fx"):
            self.assertIn(call(a,p)[0],(400,404),p)
    def test_private_ledger_rejected_when_mixed(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d,"l.jsonl")
            base={"initial_eur":"10000","equity_eur":"10000","cash_eur":"10000","fees_eur":"0"}
            f.write_text(json.dumps({**base,"ts":1,"source":"synthetic_fixture"})+"\n"+json.dumps({**base,"ts":2,"source":"real_time_paper"})+"\n")
            os.environ["REPORT_SNAPSHOTS"]=str(f)
            self.assertEqual(call(app(),"/api/reports/daily/2026-12-07")[0],409)
        os.environ.pop("REPORT_SNAPSHOTS")

if __name__=="__main__":unittest.main()
