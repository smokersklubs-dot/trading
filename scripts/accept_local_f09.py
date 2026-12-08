"""Non-destructive acceptance of the dedicated local F09 pilot.
Creates one synthetic experiment and one paper session. No service restarts or live feeds.
"""
import argparse,base64,hashlib,json,os,subprocess,time,uuid
from datetime import datetime,timezone
from pathlib import Path
from urllib.request import Request,build_opener,ProxyHandler,HTTPRedirectHandler
from urllib.error import HTTPError
from scripts.local_f09 import ROOT,compose,docker_check,project,read_secrets,run

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

class LocalAPI:
    def __init__(self,password):
        self.auth="Basic "+base64.b64encode(("research:"+password).encode()).decode()
        self.opener=build_opener(ProxyHandler({}),NoRedirect())
    def call(self,path,body=None):
        if not path.startswith(("/api/","/health")):raise ValueError("Unexpected local endpoint")
        headers={"Authorization":self.auth}
        if body is not None:headers["Content-Type"]="application/json"
        req=Request("http://127.0.0.1:8000"+path,headers=headers,data=None if body is None else json.dumps(body).encode())
        with self.opener.open(req,timeout=15) as r:
            raw=r.read(8_000_001)
            if len(raw)>8_000_000:raise ValueError("Response exceeds local acceptance budget")
            return json.loads(raw)

def require(condition,name):
    if not condition:raise ValueError(name)

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def wait_ready(api,seconds=60):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        try:
            s=api.call("/api/security/status")
            if s["monitor"]["state"]=="healthy" and s["worker"]["state"] in ("idle","busy"):
                return s
        except (OSError,ValueError,HTTPError):pass
        time.sleep(2)
    raise ValueError("Monitor or worker not ready")

def health(api):
    h=api.call("/health");s=api.call("/api/security/status");p=api.call("/api/paper/status")
    require(h.get("status")=="ok","health endpoint")
    require(s["database_role"]=="sklubs_app","database least privilege role")
    require(s["monitor"]["state"]=="healthy","monitor heartbeat")
    require(s["worker"]["state"] in ("idle","busy"),"worker heartbeat")
    require(s["expired_jobs"]==0,"expired experiment leases")
    require(s["live_orders"] is False and s["market_feed"]=="blocked" and p["live_orders"] is False and p["market_feed_connected"] is False,"feed and real execution blocked")
    return {"monitor":s["monitor"]["state"],"worker":s["worker"]["state"],"queued":s["queued"]}

def accept(root,api,seconds,interval,report):
    running=set(compose(root,"ps","--services","--status","running").splitlines())
    require({"db","terminal","worker","monitor"}<=running,"four required services running")
    binding=compose(root,"port","terminal","8000").strip()
    require(binding=="127.0.0.1:8000","terminal loopback port")
    wait_ready(api)
    health(api);report["checks"].append("local service readiness, heartbeat, loopback and blocked live feed")
    jid=str(uuid.uuid4())
    job={"id":jid,"dataset":"DEMO-A-1h","entry":{"mode":"all","rules":[["close",">",0]]},"exit":{"mode":"all","rules":[["close","<",0]]},"train":90,"test":45}
    api.call("/api/os/jobs",job)
    deadline=time.monotonic()+150
    while time.monotonic()<deadline:
        d=api.call("/api/os/jobs/"+jid)
        if d["status"]=="done":break
        if d["status"] in ("failed","cancelled"):raise ValueError("Research worker did not complete synthetic job")
        time.sleep(2)
    else:raise ValueError("Synthetic job exceeded acceptance deadline")
    require(len(d["result"]["result"]["folds"])==6,"expected walk-forward fold count")
    report["checks"].append("real worker processed synthetic walk-forward job")
    sid=str(uuid.uuid4());path="/api/paper/sessions/"+sid
    api.call("/api/paper/sessions",{"id":sid})
    req={"request_id":str(uuid.uuid4()),"expected_revision":0,"action":"advance","count":40}
    a=api.call(path+"/command",req);b=api.call(path+"/command",req)
    require(a["revision"]==1 and a["state"]["fills"]==1 and b["duplicate"] and a["state"]==b["state"],"simulated fill and idempotency")
    stop=api.call(path+"/command",{"request_id":str(uuid.uuid4()),"expected_revision":1,"action":"stop"})
    require(stop["state"]["status"]=="halted" and stop["state"]["reason"]=="operator_kill_switch","latched emergency stop")
    frozen=digest(api.call(path));report["checks"].append("synthetic execution, idempotency and latched stop")
    report["synthetic_job_id"]=jid;report["synthetic_session_id"]=sid
    start=time.monotonic();n=0;worst=0.
    while True:
        t=time.monotonic()
        health(api)
        require(digest(api.call(path))==frozen,"persisted paper state changed unexpectedly")
        n+=1;worst=max(worst,time.monotonic()-t)
        elapsed=time.monotonic()-start
        report["soak"]={"requested_seconds":seconds,"actual_seconds":round(elapsed,2),"samples":n,"max_probe_seconds":round(worst,3)}
        if elapsed>=seconds:break
        time.sleep(min(interval,seconds-elapsed))
    require(api.call("/api/os/jobs/"+jid)["status"]=="done","persisted experiment lost")
    report["checks"].append("repeated service/heartbeat checks and unchanged persisted paper state")

def write_report(root,report):
    folder=Path(root)/"reports"
    if folder.is_symlink():raise ValueError("Unsafe reports directory")
    folder.mkdir(mode=0o700,exist_ok=True)
    name="f09-local-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid.uuid4().hex[:8]+".json"
    path=folder/name
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w") as f:json.dump(report,f,indent=2,allow_nan=False)
    return path

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--seconds",type=int,default=900)
    p.add_argument("--interval",type=int,default=15)
    p.add_argument("--confirm-synthetic-test",action="store_true",help="Creates one retained synthetic experiment and paper session")
    a=p.parse_args()
    if not a.confirm_synthetic_test:p.error("Explicit confirmation required")
    if not 60<=a.seconds<=14400 or not 5<=a.interval<=60:p.error("60–14400 seconds; interval 5–60 seconds")
    report={"scope":"github_actions_linux" if os.getenv("GITHUB_ACTIONS")=="true" else "local_operator_machine",
            "started_utc":datetime.now(timezone.utc).isoformat(),"status":"failed","checks":[],
            "agent_execution":"not_tested","market_feed":"not_activated","production_approved":False}
    try:
        report["prerequisites"]=docker_check(ROOT)
        report["commit"]=run(["git","rev-parse","HEAD"],ROOT).strip()
        report["tracked_worktree_dirty"]=bool(run(["git","status","--porcelain","--untracked-files=no"],ROOT).strip())
        report["project"]=project(ROOT)
        api=LocalAPI(read_secrets(ROOT)["TERMINAL_PASSWORD"])
        accept(ROOT,api,a.seconds,a.interval,report)
        report["status"]="passed"
    except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError) as e:
        report["failure"]=str(e) if isinstance(e,ValueError) else type(e).__name__
    finally:
        report["finished_utc"]=datetime.now(timezone.utc).isoformat()
        path=write_report(ROOT,report)
        print("F09_ACCEPTANCE "+json.dumps(report,allow_nan=False))
        print("Report saved: "+path.name)
    if report["status"]!="passed":raise SystemExit(1)
if __name__=="__main__":main()
