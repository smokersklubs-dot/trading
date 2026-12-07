import copy,json,tempfile,unittest
from pathlib import Path
from scripts.check_compose_v20 import verify
from scripts.soak_v20 import check
from scripts.probe_cryptohft_v20 import parse
from scripts.local_v20 import project

def sample_config():
    name="sklubs-v20-test"
    def vol(k,target,ro=False):return {"source":k,"target":target,"type":"volume","read_only":ro}
    pv=[vol("paper20_state","/state"),vol("paper20_reports","/reports")]
    common={"network_mode":"none","read_only":True,"cap_drop":["ALL"],"security_opt":["no-new-privileges:true"],"build":{"dockerfile":"market_v20/Dockerfile"},"volumes":pv}
    services={"db":{},"bootstrap":{},"worker":{},"monitor":{},"paper-report-init":{},
        "terminal":{"ports":[{"host_ip":"127.0.0.1","published":"8000","target":8000}],"environment":{"DATABASE_URL":"postgresql://sklubs_app:TEST@db:5432/trading","V20_REPORT_DIR":"/data/v20-reports"},"volumes":[vol("paper_reports","/data/v15-reports",True),vol("paper20_reports","/data/v20-reports",True)]},
        "paper-v15":{"network_mode":"none","read_only":True,"cap_drop":["ALL"],"volumes":[vol("v15_state","/state"),vol("paper_reports","/reports")]},
        "paper-v20":{**common,"command":["--state","/state","--reports","/reports","--confirm-synthetic","--pace-ms","100"]},
        "paper20-init":{**copy.deepcopy(common),"user":"0:0","cap_add":["CHOWN","FOWNER"],"entrypoint":["sh","-ec"],"command":["chmod 0700 /state; chmod 0755 /reports; chown 10020:10020 /state /reports"]}}
    return {"name":name,"services":services,"networks":{"backend":{"internal":True}},"volumes":{k:{"name":name+"_"+k} for k in ("pgdata","history","v15_state","paper_reports","paper20_state","paper20_reports")}}
def sample():
    f={"live_orders":False,"promotion_allowed":False,"real_capital_eur":0}
    r={**f,"session":"synthetic","source":"synthetic_fixture","live_connected":False,"observations":300,"orders":12,"fault":None,"halted":False,"journal_head":"a"*64}
    snap={**f,"status":"completed","market_feed_connected":False,"instance_id":"a"*32,"published_ns":"1000","process_elapsed_s":3,"report":r}
    return ({**f,"heartbeat":"fresh","age_seconds":1,"market_feed_connected":False,"snapshot":snap},
        {"database_role":"sklubs_app","monitor":{"state":"healthy"},"worker":{"state":"idle"},"expired_jobs":0},
        {"release_approved":False,"hft_runtime":"excluded","live_orders":False})
class TargetTests(unittest.TestCase):
    def test_isolation(self):
        d=sample_config();self.assertTrue(verify(d)["paper20_private_state"])
        for change in (lambda x:x["services"]["paper-v20"].update(network_mode="host"),
                       lambda x:x["services"]["terminal"]["volumes"].append({"source":"paper20_state","target":"/state","type":"volume","read_only":True}),
                       lambda x:x["volumes"]["paper20_state"].update(external=True),
                       lambda x:x["services"]["paper-v20"].update(environment={"KEY":"test"})):
            x=copy.deepcopy(d);change(x)
            with self.assertRaises(ValueError):verify(x)
    def test_project_identity(self):
        self.assertNotEqual(project("/tmp/a"),project("/tmp/b"));self.assertTrue(project("/tmp/a").startswith("sklubs-v20-"))
    def test_soak_restart_and_stale(self):
        a,b,c=sample();p=check(a,b,c)
        a["snapshot"]["published_ns"]="2000";a["snapshot"]["process_elapsed_s"]=4
        self.assertEqual(check(a,b,c,p)["orders"],12)
        for key,val in (("instance_id","b"*32),("published_ns","1000")):
            r=copy.deepcopy(a);r["snapshot"][key]=val
            with self.assertRaises(ValueError):check(r,b,c,p)
        r=copy.deepcopy(a);r["snapshot"]["report"]["orders"]=13
        with self.assertRaises(ValueError):check(r,b,c,p)
        r=copy.deepcopy(a);r["heartbeat"]="stale"
        with self.assertRaises(ValueError):check(r,b,c,p)
    def test_catalog(self):
        raw=json.dumps({"exchange":"kraken_spot","data_type":"trades","count":3,"symbols":["XBT/EUR","ETH/EUR","BTCUSDT"]}).encode()
        r=parse(raw,"kraken_spot","trades")
        self.assertEqual(r["exact_name_candidates"],{"BTC/EUR":["XBT/EUR"],"ETH/EUR":["ETH/EUR"]})
        with self.assertRaises(ValueError):parse(raw,"okx_spot","trades")
if __name__=="__main__":unittest.main()
