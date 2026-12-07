"""Validate the single-trader pilot and its opt-in references; never output secrets.

Render all profiles for this check. Profiles are not mutually exclusive; the
launcher separately refuses reference processes and explicitly selects trader.
"""
import copy,json,sys
from scripts.check_compose_v16 import verify as verify_v16

DEFAULT_SERVICES=("db","bootstrap","terminal","worker","monitor","trader")
REFERENCE_PROFILES={"paper-report-init":"reference-v15","paper-v15":"reference-v15",
                    "paper20-init":"reference-v20","paper-v20":"reference-v20"}
TRADER_COMMAND=["python","-m","trader","run","--db","/data/trader/trader.db","--synthetic","demo-effect",
                "--execution-mode","bid_ask_fixture","--follow","60"]
TRADER_HEALTHCHECK=["CMD","python","-c","import json,os,time; r=json.load(open('/data/trader/trader.db.heartbeat.json')); assert type(r['updated_at']) is int and 0<=time.time()-r['updated_at']<=180; assert r['source']=='synthetic_fixture' and r['mode'] in ('fixture_complete','waiting_for_bars','processed_bars'); assert type(r['pid']) is int and r['pid']>0; os.kill(r['pid'],0)"]

def mounts(s):
    v=s.get("volumes",[])
    if not isinstance(v,list) or any(not isinstance(x,dict) or "target" not in x for x in v):
        raise ValueError("Resolved volumes required")
    r={x["target"]:x for x in v}
    if len(r)!=len(v):raise ValueError("Duplicate mount")
    return r
def verify(d):
    services=d["services"]
    old=copy.deepcopy(d)
    if set(services)!=set(DEFAULT_SERVICES)|set(REFERENCE_PROFILES):raise ValueError("Unexpected service")
    for name,profile in REFERENCE_PROFILES.items():
        if services[name].get("profiles")!=[profile]:raise ValueError("Reference services must be opt-in")
    for name in DEFAULT_SERVICES:
        s=services[name]
        if s.get("profiles"):raise ValueError("Default services cannot require reference profiles")
        deps=s.get("depends_on",{})
        if not isinstance(deps,dict) or set(deps)-set(DEFAULT_SERVICES):raise ValueError("Default service depends on a reference")
    paper=services["paper-v20"];init=services["paper20-init"];term=services["terminal"];trader=services["trader"]
    for name in ("paper-v20","paper20-init","trader"):
        s=services[name]
        if s.get("network_mode")!="none" or s.get("networks") or s.get("environment") or s.get("env_file") or s.get("secrets") or s.get("configs") or s.get("ports") or s.get("devices") or s.get("privileged"):
            raise ValueError("V20 network, credentials or privilege")
        if not s.get("read_only") or "ALL" not in s.get("cap_drop",[]) or not any(x in ("no-new-privileges:true","no-new-privileges") for x in s.get("security_opt",[])):
            raise ValueError("V20 container isolation")
        if s.get("pid")=="host" or s.get("ipc")=="host" or s.get("volumes_from"):
            raise ValueError("V20 host access")
        build=s.get("build",{})
        expected="Dockerfile" if name=="trader" else "market_v20/Dockerfile"
        if not isinstance(build,dict) or build.get("dockerfile","Dockerfile")!=expected:raise ValueError("V20 build scope")
    if trader.get("cap_add") or trader.get("user")!="10001:10001" or trader.get("entrypoint") or trader.get("image"):
        raise ValueError("Trader runtime escalation")
    if trader.get("command")!=TRADER_COMMAND:raise ValueError("Trader synthetic command")
    health=trader.get("healthcheck",{})
    if health.get("disable") or health.get("test")!=TRADER_HEALTHCHECK:raise ValueError("Trader process heartbeat required")
    tmpfs=trader.get("tmpfs",[])
    if not isinstance(tmpfs,list) or len(tmpfs)!=1 or not tmpfs[0].startswith("/tmp:"):
        raise ValueError("Trader tmpfs scope")
    if paper.get("cap_add") or paper.get("user") in ("0","0:0","root") or paper.get("entrypoint"):
        raise ValueError("V20 runtime escalation")
    if paper.get("command")!=["--state","/state","--reports","/reports","--confirm-synthetic","--pace-ms","100"]:raise ValueError("V20 synthetic command")
    if init.get("user")!="0:0" or set(init.get("cap_add",[]))!={"CHOWN","FOWNER"} or init.get("entrypoint")!=["sh","-ec"] or init.get("command")!=["chmod 0700 /state; chmod 0755 /reports; chown 10020:10020 /state /reports"]:raise ValueError("V20 init scope")
    pv,iv,tv,rv=mounts(paper),mounts(init),mounts(term),mounts(trader)
    if set(rv)!={"/data/trader"}:raise ValueError("Trader mount scope")
    for v in (rv["/data/trader"],tv.get("/data/trader",{})):
        if v.get("source")!="trader" or v.get("type")!="volume" or v.get("read_only"):
            raise ValueError("One writable trader volume is required for runtime and kill queue")
        if v.get("volume",{}).get("subpath") or v.get("volume",{}).get("nocopy"):
            raise ValueError("Trader volume cannot hide or split the session")
    if term.get("environment",{}).get("TRADER_DB")!="/data/trader/trader.db":raise ValueError("Trader database route")
    if set(pv)!={"/state","/reports"} or set(iv)!=set(pv):raise ValueError("V20 mount scope")
    for v in (pv,iv):
        if any(x.get("type")!="volume" or x.get("read_only") for x in v.values()):raise ValueError("V20 writable named volumes")
    state,report=pv["/state"]["source"],pv["/reports"]["source"]
    if (state,report)!=("paper20_state","paper20_reports") or any(pv[k]["source"]!=iv[k]["source"] for k in pv):raise ValueError("V20 volume identity")
    t=tv.get("/data/v20-reports",{})
    if t.get("source")!=report or t.get("type")!="volume" or t.get("read_only") is not True:raise ValueError("V20 readonly report")
    if term.get("environment",{}).get("V20_REPORT_DIR")!="/data/v20-reports":raise ValueError("V20 report route")
    for name,s in services.items():
        for path,v in mounts(s).items():
            if v.get("source")=="trader" and (name not in ("trader","terminal") or path!="/data/trader"):
                raise ValueError("Trader session alias")
            if name in ("paper-v20","paper20-init"):continue
            if v.get("source") in (state,report) and not (name=="terminal" and path=="/data/v20-reports" and v.get("read_only") is True):raise ValueError("Private state/report alias")
    volumes=d["volumes"];project=d.get("name")
    if not isinstance(project,str) or not project.startswith("sklubs-v20-"):raise ValueError("Dedicated V20 project")
    if set(volumes)!={"pgdata","history","v15_state","paper_reports","paper20_state","paper20_reports","trader"}:
        raise ValueError("Unexpected or missing pilot volume")
    # All named volumes, not just V20, must be scoped to this project.
    for key,v in volumes.items():
        if v.get("external") or v.get("name")!=project+"_"+key or v.get("driver_opts"):
            raise ValueError("Non-project or external volume")
    for k in ("paper-v20","paper20-init","trader"):del old["services"][k]
    ot=old["services"]["terminal"]
    ot["volumes"]=[v for v in ot["volumes"] if v["target"] not in ("/data/v20-reports","/data/trader")]
    ot["environment"].pop("V20_REPORT_DIR",None)
    ot["environment"].pop("TRADER_DB",None)
    base=verify_v16(old)
    return {**base,"services":len(services),"runtime_engine":"trader","trader_network":"none","trader_single_session":True,
            "terminal_kill_queue_writable":True,"heartbeat_scope":"process_liveness_only","reference_services":sorted(REFERENCE_PROFILES),
            "paper20_network":"none","paper20_private_state":True,"paper20_reports_read_only":True,
            "project_scoped_volumes":True,"market_feed_connected":False}
if __name__=="__main__":
    try:print(json.dumps(verify(json.load(sys.stdin))))
    except (ValueError,TypeError,KeyError,AttributeError):raise SystemExit("V20 config rejected; inspect private settings")
