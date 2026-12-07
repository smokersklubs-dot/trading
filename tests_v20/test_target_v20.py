import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,Mock,mock_open
from scripts.check_compose_v20 import verify,DEFAULT_SERVICES,REFERENCE_PROFILES,TRADER_COMMAND,TRADER_HEALTHCHECK
from scripts.soak_v20 import check
from scripts.probe_cryptohft_v20 import parse
from scripts import local_v20
from scripts.local_v20 import project

def sample_config():
    name="sklubs-v20-test"
    def vol(k,target,ro=False):return {"source":k,"target":target,"type":"volume","read_only":ro}
    pv=[vol("paper20_state","/state"),vol("paper20_reports","/reports")]
    common={"network_mode":"none","read_only":True,"cap_drop":["ALL"],"security_opt":["no-new-privileges:true"],"build":{"dockerfile":"market_v20/Dockerfile"},"volumes":pv}
    services={"db":{},"bootstrap":{},"worker":{},"monitor":{},"paper-report-init":{"profiles":["reference-v15"]},
        "terminal":{"ports":[{"host_ip":"127.0.0.1","published":"8000","target":8000}],"environment":{"DATABASE_URL":"postgresql://sklubs_app:TEST@db:5432/trading","V20_REPORT_DIR":"/data/v20-reports","TRADER_DB":"/data/trader/trader.db"},"volumes":[vol("paper_reports","/data/v15-reports",True),vol("paper20_reports","/data/v20-reports",True),vol("trader","/data/trader")]},
        "paper-v15":{"profiles":["reference-v15"],"network_mode":"none","read_only":True,"cap_drop":["ALL"],"volumes":[vol("v15_state","/state"),vol("paper_reports","/reports")]},
        "paper-v20":{**common,"profiles":["reference-v20"],"command":["--state","/state","--reports","/reports","--confirm-synthetic","--pace-ms","100"]},
        "paper20-init":{**copy.deepcopy(common),"profiles":["reference-v20"],"user":"0:0","cap_add":["CHOWN","FOWNER"],"entrypoint":["sh","-ec"],"command":["chmod 0700 /state; chmod 0755 /reports; chown 10020:10020 /state /reports"]},
        "trader":{"build":{"dockerfile":"Dockerfile"},"user":"10001:10001","network_mode":"none","read_only":True,"cap_drop":["ALL"],"security_opt":["no-new-privileges:true"],"tmpfs":["/tmp:rw,noexec,nosuid,size=32m"],"command":list(TRADER_COMMAND),"healthcheck":{"test":list(TRADER_HEALTHCHECK)},"volumes":[vol("trader","/data/trader")]}}
    return {"name":name,"services":services,"networks":{"backend":{"internal":True}},"volumes":{k:{"name":name+"_"+k} for k in ("pgdata","history","v15_state","paper_reports","paper20_state","paper20_reports","trader")}}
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
    def test_only_trader_is_a_default_paper_runtime(self):
        d=sample_config();r=verify(d)
        self.assertEqual(r["runtime_engine"],"trader")
        self.assertTrue(r["trader_single_session"])
        self.assertEqual({name for name,s in d["services"].items() if not s.get("profiles")},set(DEFAULT_SERVICES))
        for name in REFERENCE_PROFILES:
            with self.subTest(reference=name):
                changed=copy.deepcopy(d);changed["services"][name].pop("profiles")
                with self.assertRaisesRegex(ValueError,"opt-in"):verify(changed)
        for name in DEFAULT_SERVICES:
            with self.subTest(default=name):
                changed=copy.deepcopy(d);changed["services"][name]["depends_on"]={"paper-v20":{"condition":"service_started"}}
                with self.assertRaisesRegex(ValueError,"depends on a reference"):verify(changed)
        d["services"]["trader"]["profiles"]=["reference-v20"]
        with self.assertRaises(ValueError):verify(d)
    def test_trader_cannot_gain_network_credentials_or_privileges(self):
        for change in ({"network_mode":"host"},{"networks":{"backend":{}}},{"environment":{"KEY":"fixture"}},
                       {"env_file":["fixture.env"]},{"secrets":["key"]},{"ports":[{"target":9000}]},
                       {"devices":["/dev/random"]},{"privileged":True},{"read_only":False},{"cap_drop":[]},
                       {"cap_add":["SYS_ADMIN"]},{"user":"0:0"},{"entrypoint":["sh"]},
                       {"security_opt":["no-new-privileges:false"]},{"pid":"host"},{"ipc":"host"},
                       {"volumes_from":["db"]},{"image":"unreviewed"},{"build":{"dockerfile":"other"}}):
            with self.subTest(change=change):
                d=sample_config();d["services"]["trader"].update(change)
                with self.assertRaises(ValueError):verify(d)
    def test_trader_command_and_heartbeat_cannot_be_substituted(self):
        for change in ({"command":["python","-m","trader","run","--confirm-reviewed"]},
                       {"healthcheck":{"disable":True,"test":TRADER_HEALTHCHECK}},
                       {"healthcheck":{"test":["CMD","true"]}},{"tmpfs":["/data/trader"]}):
            with self.subTest(change=change):
                d=sample_config();d["services"]["trader"].update(change)
                with self.assertRaises(ValueError):verify(d)
    def test_trader_session_and_kill_queue_share_one_private_volume(self):
        def terminal_mount(d):return d["services"]["terminal"]["volumes"][-1]
        def runtime_mount(d):return d["services"]["trader"]["volumes"][0]
        for change in (lambda d:terminal_mount(d).update(read_only=True),
                       lambda d:terminal_mount(d).update(source="another_session"),
                       lambda d:runtime_mount(d).update(source="paper20_state"),
                       lambda d:runtime_mount(d).update(type="bind"),
                       lambda d:runtime_mount(d).update(volume={"subpath":"another_session"}),
                       lambda d:runtime_mount(d).update(volume={"nocopy":True}),
                       lambda d:d["services"]["worker"].update(volumes=[{"type":"volume","source":"trader","target":"/copy"}]),
                       lambda d:d["services"]["terminal"]["environment"].update(TRADER_DB="/data/trader/other.db"),
                       lambda d:d["volumes"]["trader"].update(external=True)):
            d=sample_config();change(d)
            with self.assertRaises(ValueError):verify(d)
    def test_checked_command_and_healthcheck_match_the_overlay(self):
        text=Path(__file__).resolve().parents[1].joinpath("compose.v20-paper.yaml").read_text()
        section=text.split("  trader:\n",1)[1].split("  paper20-init:\n",1)[0]
        command=next(line.strip()[len("command: "):] for line in section.splitlines() if line.strip().startswith("command: "))
        health=next(line.strip()[len("test: "):] for line in section.splitlines() if line.strip().startswith("test: "))
        self.assertEqual(json.loads(command),TRADER_COMMAND)
        self.assertEqual(json.loads(health),TRADER_HEALTHCHECK)
    def test_process_heartbeat_rejects_stale_unsafe_or_malformed_records(self):
        valid={"updated_at":990,"source":"synthetic_fixture","mode":"fixture_complete","pid":42}
        for mode in ("fixture_complete","waiting_for_bars","processed_bars"):
            with patch("builtins.open",mock_open(read_data=json.dumps({**valid,"mode":mode}))),patch("time.time",return_value=1000),patch("os.kill") as kill:
                exec(TRADER_HEALTHCHECK[3],{})
                kill.assert_called_once_with(42,0)
        for change in ({"updated_at":819},{"updated_at":1001},{"updated_at":True},
                       {"source":"historical_replay"},{"mode":"unknown"},{"pid":0},{"pid":True}):
            with self.subTest(change=change),patch("builtins.open",mock_open(read_data=json.dumps({**valid,**change}))),patch("time.time",return_value=1000),patch("os.kill") as kill:
                with self.assertRaises(AssertionError):exec(TRADER_HEALTHCHECK[3],{})
                kill.assert_not_called()
    def test_launcher_refuses_active_references_without_starting_or_stopping(self):
        for name in REFERENCE_PROFILES:
            for state in ("running","restarting","paused"):
                records=json.dumps([{"Service":"terminal","State":"running"},{"Service":name,"State":state}])
                with self.subTest(service=name,state=state),patch.object(local_v20,"prepare"),patch.object(local_v20,"check"),patch.object(local_v20,"compose",return_value=records) as compose:
                    with self.assertRaisesRegex(ValueError,"Reference services already active"):
                        local_v20.start("/tmp/private-pilot")
                    self.assertEqual(compose.call_count,1)
                    self.assertEqual(compose.call_args.args[1:],("--profile","*","ps","--all","--format","json"))
    def test_launcher_starts_only_the_explicit_default_services(self):
        before=json.dumps([{"Service":"terminal","State":"running"},{"Service":"paper-v20","State":"exited"}])
        after=json.dumps([{"Service":"terminal","State":"running"},{"Service":"trader","State":"running"}])
        with patch.object(local_v20,"prepare"),patch.object(local_v20,"check"),patch.object(local_v20,"compose",side_effect=[before,"",after]) as compose:
            result=local_v20.start("/tmp/private-pilot")
        self.assertEqual(result["engine"],"trader")
        self.assertEqual(result["running"],["terminal","trader"])
        self.assertEqual(compose.call_args_list[1].args,("/tmp/private-pilot","up","--build","-d","--wait","--wait-timeout","240",*DEFAULT_SERVICES))
    def test_launcher_refuses_unreadable_container_states_before_start(self):
        for records in ({},[{"Service":"paper-v20"}],[{"Service":False,"State":"running"}],
                        [{"Service":"paper-v20 ","State":"running"}],[{"Service":"","State":"running"}],
                        [{"Service":"paper-v20","State":""}]):
            with self.subTest(records=records),patch.object(local_v20,"prepare"),patch.object(local_v20,"check"),patch.object(local_v20,"compose",return_value=json.dumps(records)) as compose:
                with self.assertRaisesRegex(ValueError,"Cannot verify container states"):
                    local_v20.start("/tmp/private-pilot")
                self.assertEqual(compose.call_count,1)
    def test_compose_ps_accepts_empty_project_array_object_and_json_lines(self):
        one={"Service":"trader","State":"running"}
        two={"Service":"paper-v20","State":"paused"}
        for raw,expected in (("",[]),(" \n",[]),("[]",[]),(json.dumps(one),[one]),
                             (json.dumps([one,two]),[one,two]),(json.dumps(one)+"\n"+json.dumps(two),[one,two])):
            with self.subTest(raw=raw),patch.object(local_v20,"compose",return_value=raw):
                self.assertEqual(local_v20.service_states("/tmp/private-pilot"),expected)
        for raw in ("invalid json",json.dumps(one)+"\nnot-json",json.dumps(one)+"\n{}"):
            with self.subTest(raw=raw),patch.object(local_v20,"compose",return_value=raw):
                with self.assertRaisesRegex(ValueError,"Cannot verify container states"):
                    local_v20.service_states("/tmp/private-pilot")
    def test_launcher_checks_every_profile_without_starting_it(self):
        with patch.object(local_v20,"read_secrets"),patch.object(local_v20,"compose",return_value=json.dumps(sample_config())) as compose:
            self.assertEqual(local_v20.check("/tmp/private-pilot")["runtime_engine"],"trader")
        compose.assert_called_once_with("/tmp/private-pilot","--profile","*","config","--format","json")
    def test_launcher_status_uses_the_canonical_trader_route(self):
        get=Mock(return_value={"configured":True,"live_orders":False,"real_money":False,"session":{"source":"synthetic_fixture","cursor_ts":123,"orders":0,"halt":None,"kill":False,"daily_block":False}})
        with patch.object(local_v20,"read_secrets",return_value={"TERMINAL_PASSWORD":"test-only"}),patch.object(local_v20,"running_services",return_value={"terminal","trader"}),patch("scripts.soak_v16.client",return_value=get):
            result=local_v20.status("/tmp/private-pilot")
        get.assert_called_once_with("/api/trader/status")
        self.assertTrue(result["configured"]);self.assertEqual(result["cursor_ts"],123)
        self.assertFalse(result["live_orders"]);self.assertNotIn("heartbeat",result)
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
