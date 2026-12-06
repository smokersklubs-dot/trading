"""Safe local preparation: create missing secrets, never overwrite, optional Docker startup."""
import argparse,os,secrets,shutil,subprocess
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
        f.write("DB_PASSWORD="+secrets.token_hex(32)+"\nTERMINAL_PASSWORD="+secrets.token_hex(32)+"\n")
    return True

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--start",action="store_true",help="Explicitly build and start the private local Docker stack")
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    created=initialize(root)
    print("New local .env created (not printed)" if created else "Existing .env preserved")
    if not args.start:
        print("Preparation only. Review .env securely, then run python scripts/setup_local.py --start.")
        return
    if not shutil.which("docker"): raise SystemExit("Install Docker Engine/Desktop and Compose plugin first.")
    subprocess.run(["docker","compose","version"],cwd=root,check=True)
    subprocess.run(["docker","compose","config","--quiet"],cwd=root,check=True)
    subprocess.run(["docker","compose","up","--build","-d","--wait","--wait-timeout","180"],cwd=root,check=True)
    print("Local stack healthy. Open http://127.0.0.1:8000, user research; password in your local .env.")
if __name__=="__main__":main()
