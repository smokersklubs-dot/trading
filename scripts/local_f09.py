"""F09 Linux local pilot installer. Dedicated Compose project; never delete existing data."""
import argparse,hashlib,json,os,re,shutil,socket,stat,subprocess,sys
from pathlib import Path
from scripts.setup_local import initialize,upgrade_secrets

ROOT=Path(__file__).resolve().parents[1]
SECRET_KEYS=("DB_PASSWORD","TERMINAL_PASSWORD","APP_DB_PASSWORD","WORKER_DB_PASSWORD","MONITOR_DB_PASSWORD")

def project(root):
    return "sklubs-f09-"+hashlib.sha256(str(Path(root).resolve()).encode()).hexdigest()[:12]

def read_secrets(root):
    f=Path(root)/".env"
    if f.is_symlink() or not f.is_file():raise ValueError("Missing or unsafe .env; use prepare first")
    if os.name!="nt" and stat.S_IMODE(f.stat().st_mode)&0o077:
        raise ValueError("Restrict .env to mode 600 before continuing")
    values={}
    for line in f.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):continue
        k,sep,v=line.partition("=")
        if not sep or k in values or k not in SECRET_KEYS:raise ValueError("Unexpected or duplicate .env entry; review manually")
        if not re.fullmatch(r"[A-Za-z0-9._~-]{24,128}",v):raise ValueError("Invalid local secret format")
        values[k]=v
    if set(values)!=set(SECRET_KEYS) or len(set(values.values()))!=5:
        raise ValueError("Five distinct local secrets required; use explicit upgrade if needed")
    if any(not values[k].isalnum() for k in SECRET_KEYS[2:]):raise ValueError("Runtime secrets must be alphanumeric")
    return values

def clean_env():
    # Ignore ambient Compose overrides and database credentials.
    env={k:v for k,v in os.environ.items() if not k.startswith(("COMPOSE_","SKLUBS_")) and k not in SECRET_KEYS+("DATABASE_URL","DOCKER_HOST","DOCKER_CONTEXT")}
    return env

def run(args,root=ROOT,timeout=60,capture=True):
    return subprocess.run(args,cwd=root,env=clean_env(),check=True,timeout=timeout,text=True,
                          stdout=subprocess.PIPE if capture else None,stderr=subprocess.PIPE if capture else None).stdout

def compose(root,*args,timeout=60,capture=True):
    root=Path(root).resolve()
    return run(["docker","compose","--project-name",project(root),"--project-directory",str(root),
        "--env-file",str(root/".env"),"-f",str(root/"compose.yaml"),"--profile","research",*args],root,timeout,capture)

def docker_check(root):
    if sys.platform!="linux":raise ValueError("F09 installer targets Linux; other platforms need separate acceptance")
    if sys.version_info<(3,10):raise ValueError("Python 3.10+ required")
    if not shutil.which("git") or not shutil.which("docker"):raise ValueError("Install Git and local Docker Engine + Compose v2 first")
    if os.environ.get("DOCKER_HOST") or os.environ.get("DOCKER_CONTEXT"):
        raise ValueError("Unset DOCKER_HOST/DOCKER_CONTEXT; remote Docker is not supported")
    name=run(["docker","context","show"],root).strip()
    host=run(["docker","context","inspect",name,"--format","{{.Endpoints.docker.Host}}"],root).strip()
    if not host.startswith("unix://"):raise ValueError("Refusing non-local Docker endpoint")
    version=run(["docker","compose","version","--short"],root).strip()
    if not re.match(r"^v?[2-9][0-9]*\.",version):raise ValueError("Docker Compose v2 or newer required")
    info=json.loads(run(["docker","info","--format",'{{json .}}'],root))
    if info.get("OSType")!="linux":raise ValueError("Linux containers required")
    disk=shutil.disk_usage(root).free//(1024**3)
    if disk<3:raise ValueError("Insufficient free space in project filesystem")
    return {"compose_version":version,"docker_version":info.get("ServerVersion"),"engine_memory_gib":round(info.get("MemTotal",0)/1024**3,1),
            "project_free_gib":disk,"claude_cli_present":bool(shutil.which("claude")),"codex_cli_present":bool(shutil.which("codex"))}

def prepare(root,upgrade=False):
    root=Path(root).resolve()
    # A missing secret file with an existing DB must never generate replacement credentials.
    volumes=run(["docker","volume","ls","--filter","name=^"+project(root)+"_pgdata$","--format","{{.Name}}"],root).splitlines()
    if volumes and not (root/".env").is_file():raise ValueError("Existing F09 volume but missing .env; recover original credentials")
    if (root/"history").is_symlink():raise ValueError("Unsafe history symlink")
    initialize(root)
    if upgrade:upgrade_secrets(root)
    read_secrets(root)
    return project(root)

def start(root):
    prepare(root)
    compose(root,"config","--quiet")
    running=compose(root,"ps","--services","--status","running").splitlines()
    if "terminal" not in running:
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
            try:s.bind(("127.0.0.1",8000))
            except OSError:raise ValueError("Port 8000 already in use; stop conflicting service yourself")
    # Explicitly selected local project; all application packages built in Docker.
    compose(root,"up","--build","-d","--wait","--wait-timeout","240",timeout=1200,capture=False)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("command",choices=["doctor","prepare","start","status","stop"])
    p.add_argument("--upgrade-secrets",action="store_true",help="Explicitly append missing F08 runtime role secrets to .env")
    a=p.parse_args()
    try:
        info=docker_check(ROOT)
        if a.command=="doctor":
            print(json.dumps(info,indent=2));return
        if a.command=="prepare":
            prepare(ROOT,a.upgrade_secrets)
            print("Local configuration ready; credentials not printed.");return
        if a.upgrade_secrets:raise ValueError("Use prepare --upgrade-secrets first")
        if a.command=="start":
            start(ROOT)
            print("Open http://127.0.0.1:8000 (research; password in your local .env). Worker and monitor started.");return
        read_secrets(ROOT)
        if a.command=="stop":
            compose(ROOT,"stop",timeout=120)
            print("Local F09 services stopped; volumes preserved.");return
        print(json.dumps({"project":project(ROOT),"running":compose(ROOT,"ps","--services","--status","running").splitlines()},indent=2))
    except (ValueError,OSError,subprocess.SubprocessError) as e:
        # Never print command output containing a resolved environment or credentials.
        print("F09 blocked: "+(str(e) if isinstance(e,ValueError) else type(e).__name__)+". Review local prerequisites and private Docker logs.",file=sys.stderr)
        raise SystemExit(1)
if __name__=="__main__":main()
