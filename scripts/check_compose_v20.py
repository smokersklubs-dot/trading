"""Validate rendered V16 + V20 private pilot config; never output secrets."""
import copy,json,sys
from scripts.check_compose_v16 import verify as verify_v16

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
    if set(services)!={"db","bootstrap","terminal","worker","monitor","paper-report-init","paper-v15","paper20-init","paper-v20"}:raise ValueError("Unexpected service")
    paper=services["paper-v20"];init=services["paper20-init"];term=services["terminal"]
    for s in (paper,init):
        if s.get("network_mode")!="none" or s.get("networks") or s.get("environment") or s.get("env_file") or s.get("secrets") or s.get("configs") or s.get("ports") or s.get("devices") or s.get("privileged"):
            raise ValueError("V20 network, credentials or privilege")
        if not s.get("read_only") or "ALL" not in s.get("cap_drop",[]) or not any(x.startswith("no-new-privileges") for x in s.get("security_opt",[])):
            raise ValueError("V20 container isolation")
        if s.get("pid")=="host" or s.get("ipc")=="host" or s.get("volumes_from"):
            raise ValueError("V20 host access")
        if s.get("build",{}).get("dockerfile")!="market_v20/Dockerfile":raise ValueError("V20 build scope")
    if paper.get("cap_add") or paper.get("user") in ("0","0:0","root") or paper.get("entrypoint"):
        raise ValueError("V20 runtime escalation")
    if paper.get("command")!=["--state","/state","--reports","/reports","--confirm-synthetic","--pace-ms","100"]:raise ValueError("V20 synthetic command")
    if init.get("user")!="0:0" or set(init.get("cap_add",[]))!={"CHOWN","FOWNER"} or init.get("entrypoint")!=["sh","-ec"] or init.get("command")!=["chmod 0700 /state; chmod 0755 /reports; chown 10020:10020 /state /reports"]:raise ValueError("V20 init scope")
    pv,iv,tv=mounts(paper),mounts(init),mounts(term)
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
            if name in ("paper-v20","paper20-init"):continue
            if v.get("source") in (state,report) and not (name=="terminal" and path=="/data/v20-reports" and v.get("read_only") is True):raise ValueError("Private state/report alias")
    volumes=d["volumes"];project=d.get("name")
    if not isinstance(project,str) or not project.startswith("sklubs-v20-"):raise ValueError("Dedicated V20 project")
    # All named volumes, not just V20, must be scoped to this project.
    for key,v in volumes.items():
        if v.get("external") or v.get("name")!=project+"_"+key or v.get("driver_opts"):
            raise ValueError("Non-project or external volume")
    for k in ("paper-v20","paper20-init"):del old["services"][k]
    ot=old["services"]["terminal"]
    ot["volumes"]=[v for v in ot["volumes"] if v["target"]!="/data/v20-reports"]
    ot["environment"].pop("V20_REPORT_DIR",None)
    base=verify_v16(old)
    return {**base,"services":len(services),"paper20_network":"none","paper20_private_state":True,"paper20_reports_read_only":True,"project_scoped_volumes":True,"market_feed_connected":False}
if __name__=="__main__":
    try:print(json.dumps(verify(json.load(sys.stdin))))
    except (ValueError,TypeError,KeyError,AttributeError):raise SystemExit("V20 config rejected; inspect private settings")
