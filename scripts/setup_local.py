"""Safe local preparation: create missing secrets, never overwrite, optional Docker startup."""
import argparse,os,secrets,shutil,subprocess,re,stat
from pathlib import Path

def initialize(root):
    root=Path(root)
    (root/"history").mkdir(exist_ok=True)
    env=root/".env"
    try:
        fd=os.open(env,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    except FileExistsError:
        if not env.is_file() or env.is_symlink(): raise ValueError("Unsafe .env path")
        return False
    with os.fdopen(fd,"w") as f:
        for key in ("DB_PASSWORD","TERMINAL_PASSWORD","APP_DB_PASSWORD","WORKER_DB_PASSWORD","MONITOR_DB_PASSWORD"):
            f.write(key+"="+secrets.token_hex(32)+"\n")
    return True

def upgrade_secrets(root):
    """Explicit local migration; append missing runtime secrets without replacing existing values."""
    env=Path(root)/".env"
    if env.is_symlink() or not env.is_file():raise ValueError("Unsafe .env path")
    if os.name!="nt" and stat.S_IMODE(env.stat().st_mode)&0o077:raise ValueError("Restrict .env to mode 600 before upgrading")
    raw=env.read_text();existing={}
    for line in raw.splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            k,sep,v=line.partition("=")
            if not sep or k in existing:raise ValueError("Invalid or duplicate .env entry")
            existing[k]=v
    required=("APP_DB_PASSWORD","WORKER_DB_PASSWORD","MONITOR_DB_PASSWORD")
    missing=[k for k in required if k not in existing]
    if any(k in existing and not re.fullmatch(r"[A-Za-z0-9]{24,}",existing[k]) for k in required):raise ValueError("Existing runtime secret invalid; review manually")
    if not missing:return False
    fd=os.open(env,os.O_WRONLY|os.O_APPEND|getattr(os,"O_NOFOLLOW",0))
    with os.fdopen(fd,"a") as f:
        f.write(("" if raw.endswith("\n") else "\n")+"".join(k+"="+secrets.token_hex(32)+"\n" for k in missing))
    return True

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--start",action="store_true",help="Explicitly build and start the private local Docker stack")
    parser.add_argument("--upgrade-secrets",action="store_true",help="Explicitly append missing F08 runtime role secrets to existing .env")
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    created=initialize(root)
    print("New local .env created (not printed)" if created else "Existing .env preserved")
    if args.upgrade_secrets:
        print("Runtime secrets appended" if upgrade_secrets(root) else "Runtime secrets already present")
    if not args.start:
        print("Preparation only. Review .env securely, then run python scripts/setup_local.py --start.")
        return
    if not shutil.which("docker"): raise SystemExit("Install Docker Engine/Desktop and Compose plugin first.")
    subprocess.run(["docker","compose","version"],cwd=root,check=True)
    subprocess.run(["docker","compose","config","--quiet"],cwd=root,check=True)
    subprocess.run(["docker","compose","up","--build","-d","--wait","--wait-timeout","180"],cwd=root,check=True)
    print("Local stack healthy. Open http://127.0.0.1:8000, user research; password in your local .env.")
if __name__=="__main__":main()
