"""Local Linux deployment launcher; V20 synthetic only. No remote access."""
import argparse,hashlib,json,socket,subprocess,sys
from pathlib import Path
from scripts.local_f09 import ROOT,read_secrets,docker_check,run
from scripts.setup_local import initialize
from scripts.check_compose_v20 import verify
from scripts.target_preflight_v16 import inspect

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
    return verify(json.loads(compose(root,"config","--format","json")))
def start(root):
    prepare(root);check(root)
    running=compose(root,"ps","--services","--status","running").splitlines()
    if "terminal" not in running:
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
            try:s.bind(("127.0.0.1",8000))
            except OSError:raise ValueError("Port 8000 occupied; do not stop another application automatically")
    compose(root,"up","--build","-d","--wait","--wait-timeout","240",timeout=1200)
    return {"project":project(root),"running":compose(root,"ps","--services","--status","running").splitlines(),"terminal":"http://127.0.0.1:8000","mode":"synthetic_only","live_orders":False}
def main():
    p=argparse.ArgumentParser(description="V20 private pilot installation")
    p.add_argument("command",choices=("doctor","prepare","check","start","status","stop"))
    p.add_argument("--confirm-synthetic",action="store_true")
    a=p.parse_args()
    try:
        if a.command=="doctor":
            info=inspect(ROOT);print(json.dumps({**info,"project":project(ROOT),"scope":"synthetic_private_pilot","recommended_memory_gib":8,"live_orders":False},indent=2));return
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
        from scripts.soak_v16 import client
        r=client(read_secrets(ROOT)["TERMINAL_PASSWORD"])("/api/paper-v20/status")
        snap=r.get("snapshot") or {}
        print(json.dumps({"project":project(ROOT),"running":compose(ROOT,"ps","--services","--status","running").splitlines(),"heartbeat":r.get("heartbeat"),"service_status":snap.get("status"),"observations":(snap.get("report") or {}).get("observations"),"live_orders":False},indent=2))
    except (ValueError,OSError,subprocess.SubprocessError,KeyError,TypeError) as e:
        print("V20 blocked: "+(str(e) if isinstance(e,ValueError) else type(e).__name__)+". Review private diagnostics.",file=sys.stderr)
        raise SystemExit(1)
if __name__=="__main__":main()
