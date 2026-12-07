"""Inspect resolved staging definition; never echo secret-containing Compose JSON."""
import json,sys
def verify(d):
    services=d["services"];expected={"db","bootstrap","terminal","worker","monitor","paper-report-init","paper-v15"}
    if set(services)!=expected:raise ValueError("Unexpected service")
    paper=services["paper-v15"];terminal=services["terminal"]
    if paper.get("network_mode")!="none" or paper.get("networks") or paper.get("environment"):raise ValueError("Paper isolation")
    if not paper.get("read_only") or "ALL" not in paper.get("cap_drop",[]):raise ValueError("Paper permissions")
    for name,s in services.items():
        if s.get("privileged") or s.get("network_mode")=="host" or s.get("devices"):raise ValueError("Elevated service")
        for v in s.get("volumes",[]):
            if "docker.sock" in str(v):raise ValueError("Docker socket")
        if name!="terminal" and s.get("ports"):raise ValueError("Unexpected exposed port")
    ports=terminal.get("ports",[])
    if len(ports)!=1 or ports[0].get("host_ip")!="127.0.0.1" or int(ports[0].get("published",0))!=8000 or ports[0].get("target")!=8000:raise ValueError("Loopback-only terminal required")
    def mounts(s):return {v["target"]:v for v in s.get("volumes",[])}
    tv,pv=mounts(terminal),mounts(paper)
    if not tv["/data/v15-reports"].get("read_only") or tv["/data/v15-reports"]["source"]!=pv["/reports"]["source"]:raise ValueError("Summary mount")
    if "/state" in tv or any(v["source"]==pv["/state"]["source"] for v in tv.values()):raise ValueError("Private state exposure")
    if set(pv)!={"/state","/reports"} or any(v.get("type")!="volume" for v in pv.values()):raise ValueError("Named paper volumes required")
    if not d["networks"]["backend"].get("internal"):raise ValueError("Database backend isolation")
    if "sklubs_app:" not in terminal.get("environment",{}).get("DATABASE_URL",""):raise ValueError("Runtime app role")
    return {"services":len(services),"paper_network":"none","terminal_loopback":True,"private_volume":True,"reports_read_only":True,"live_orders":False}
if __name__=="__main__":
    print(json.dumps(verify(json.load(sys.stdin))))
