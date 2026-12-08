"""Explicit Linux-only private staging installer; preserve all existing volumes."""
import argparse,hashlib,json,sys,socket,subprocess
from pathlib import Path
from scripts.local_f09 import ROOT,read_secrets,docker_check,run
from scripts.setup_local import initialize
from scripts.check_compose_v16 import verify

def project(root):
    return "sklubs-v16-"+hashlib.sha256(str(Path(root).resolve()).encode()).hexdigest()[:12]
def compose(root,*args,timeout=60,capture=True):
    root=Path(root).resolve()
    return run(["docker","compose","--project-name",project(root),"--project-directory",str(root),"--env-file",str(root/".env"),"-f",str(root/"compose.v16.yaml"),*args],root,timeout,capture)
def prepare(root):
    root=Path(root).resolve()
    existing=run(["docker","volume","ls","--format","{{.Name}}"],root).splitlines()
    if any(n.startswith(project(root)+"_") for n in existing) and not (root/".env").is_file():raise ValueError("Existing V16 volume with missing .env; recover original secrets")
    if (root/"history").is_symlink():raise ValueError("Unsafe history")
    initialize(root);read_secrets(root)
    return project(root)
def start(root):
    prepare(root)
    verify(json.loads(compose(root,"config","--format","json")))
    running=compose(root,"ps","--services","--status","running").splitlines()
    if "terminal" not in running:
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
            try:s.bind(("127.0.0.1",8000))
            except OSError:raise ValueError("Port 8000 already in use; resolve explicitly")
    compose(root,"up","--build","-d","--wait","--wait-timeout","240",timeout=1200,capture=False)
def main():
    p=argparse.ArgumentParser(description="V16 private synthetic staging")
    p.add_argument("command",choices=["doctor","prepare","start","status","stop"])
    p.add_argument("--confirm-synthetic",action="store_true")
    a=p.parse_args()
    try:
        info=docker_check(ROOT)
        if a.command=="doctor":
            print(json.dumps(info|{"project":project(ROOT),"scope":"synthetic_private_staging","real_orders":False},indent=2));return
        if a.command=="prepare":
            prepare(ROOT);print("V16 local configuration prepared. Secrets not printed.");return
        if a.command=="start":
            if not a.confirm_synthetic:raise ValueError("Explicit synthetic pilot confirmation required")
            start(ROOT);print("V16 private pilot at http://127.0.0.1:8000; verify release gates.");return
        read_secrets(ROOT)
        if a.command=="stop":
            compose(ROOT,"stop",timeout=120);print("V16 stopped; volumes preserved.");return
        print(json.dumps({"project":project(ROOT),"running":compose(ROOT,"ps","--services","--status","running").splitlines()},indent=2))
    except (ValueError,OSError,subprocess.SubprocessError) as e:
        print("V16 blocked: "+(str(e) if isinstance(e,ValueError) else type(e).__name__)+". Review local prerequisites and private logs.",file=sys.stderr)
        raise SystemExit(1)
if __name__=="__main__":main()
