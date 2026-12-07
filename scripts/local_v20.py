"""Local Linux launcher for the single synthetic trader. No remote access.

Historical V15/V20 paper services are explicit references, never co-started here.
"""
import argparse,hashlib,json,socket,subprocess,sys
from pathlib import Path
from scripts.local_f09 import ROOT,read_secrets,docker_check,run
from scripts.setup_local import initialize
from scripts.check_compose_v20 import verify,DEFAULT_SERVICES,REFERENCE_PROFILES
from scripts.target_preflight_v16 import inspect

REFERENCE_SERVICES=frozenset(REFERENCE_PROFILES)

def project(root):
    return "sklubs-v20-"+hashlib.sha256(str(Path(root).resolve()).encode()).hexdigest()[:12]
def compose(root,*args,timeout=60,capture=True):
    root=Path(root).resolve()
    return run(["docker","compose","--project-name",project(root),"--project-directory",str(root),"--env-file",str(root/".env"),"-f",str(root/"compose.v16.yaml"),"-f",str(root/"compose.v20-paper.yaml"),*args],root,timeout,capture)
def prepare(root):
    root=Path(root).resolve()
    names=run(["docker","volume","ls","--format","{{.Name}}"],root).splitlines()
    if any(v.startswith(project(root)+"_") for v in names) and not (root/".env").is_file():raise ValueError("Existing volumes; recover original credentials")
    if (root/"history").is_symlink():raise ValueError("Unsafe history")
    initialize(root);read_secrets(root)
    return project(root)
def check(root):
    read_secrets(root)
    # Inspect inactive reference definitions too; this command starts nothing.
    return verify(json.loads(compose(root,"--profile","*","config","--format","json")))
def service_states(root):
    # Include inactive profiles and temporarily paused/restarting containers.
    raw=compose(root,"--profile","*","ps","--all","--format","json").strip()
    # Compose versions emit an array, one object per line, or no output for a
    # fresh project. Nonzero command exits are still raised by compose/run.
    try:
        if not raw:records=[]
        else:
            try:records=json.loads(raw)
            except json.JSONDecodeError:records=[json.loads(line) for line in raw.splitlines() if line.strip()]
            if isinstance(records,dict):records=[records]
    except json.JSONDecodeError as exc:
        raise ValueError("Cannot verify container states") from exc
    if not isinstance(records,list) or any(not isinstance(r,dict) or not isinstance(r.get("Service"),str)
                                          or not r["Service"] or r["Service"]!=r["Service"].strip()
                                          or not isinstance(r.get("State"),str) or not r["State"]
                                          or r["State"]!=r["State"].strip() for r in records):
        raise ValueError("Cannot verify container states")
    return records
def running_services(root):
    return {r["Service"] for r in service_states(root) if r["State"]=="running"}
def refuse_reference_runtime(running):
    references=running&REFERENCE_SERVICES
    if references:
        raise ValueError("Reference services already active: "+", ".join(sorted(references))+"; stop them explicitly before starting trader")
def start(root):
    prepare(root);check(root)
    records=service_states(root)
    active={r["Service"] for r in records if r["State"] not in ("created","exited","dead")}
    refuse_reference_runtime(active)
    running={r["Service"] for r in records if r["State"]=="running"}
    if "terminal" not in running:
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
            try:s.bind(("127.0.0.1",8000))
            except OSError:raise ValueError("Port 8000 occupied; do not stop another application automatically")
    compose(root,"up","--build","-d","--wait","--wait-timeout","240",*DEFAULT_SERVICES,timeout=1200)
    records=service_states(root)
    active={r["Service"] for r in records if r["State"] not in ("created","exited","dead")}
    refuse_reference_runtime(active)
    running={r["Service"] for r in records if r["State"]=="running"}
    return {"project":project(root),"running":sorted(running),"terminal":"http://127.0.0.1:8000","engine":"trader","mode":"synthetic_only","live_orders":False}
def status(root):
    from scripts.soak_v16 import client
    r=client(read_secrets(root)["TERMINAL_PASSWORD"])("/api/trader/status")
    session=r.get("session") or {}
    return {"project":project(root),"running":sorted(running_services(root)),"engine":"trader",
            "configured":r.get("configured",False),"source":session.get("source"),
            "cursor_ts":session.get("cursor_ts"),"orders":session.get("orders"),
            "halt":session.get("halt"),"kill":session.get("kill"),"daily_block":session.get("daily_block"),
            "live_orders":r.get("live_orders"),"real_money":r.get("real_money")}
def main():
    p=argparse.ArgumentParser(description="Unified trader private synthetic pilot installation")
    p.add_argument("command",choices=("doctor","prepare","check","start","status","stop"))
    p.add_argument("--confirm-synthetic",action="store_true")
    a=p.parse_args()
    try:
        if a.command=="doctor":
            info=inspect(ROOT);print(json.dumps({**info,"project":project(ROOT),"engine":"trader","scope":"synthetic_private_pilot","recommended_memory_gib":8,"live_orders":False},indent=2));return
        docker_check(ROOT)
        if a.command=="prepare":
            prepare(ROOT);print("Local V20 credentials prepared or preserved. Not printed.");return
        if a.command=="check":
            print(json.dumps(check(ROOT),indent=2));return
        if a.command=="start":
            if not a.confirm_synthetic:raise ValueError("Explicit synthetic-only confirmation required")
            print(json.dumps(start(ROOT),indent=2));return
        check(ROOT)
        if a.command=="stop":
            compose(ROOT,"stop",timeout=120);print("Only V20 project stopped; volumes preserved.");return
        print(json.dumps(status(ROOT),indent=2))
    except (ValueError,OSError,subprocess.SubprocessError,KeyError,TypeError) as e:
        print("V20 blocked: "+(str(e) if isinstance(e,ValueError) else type(e).__name__)+". Review private diagnostics.",file=sys.stderr)
        raise SystemExit(1)
if __name__=="__main__":main()
