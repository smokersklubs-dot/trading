"""No networking or order execution. Operator CLI, Linux."""
import argparse,json,uuid,os,fcntl,re
from pathlib import Path
from market_v9.fixtures import archive_demo
from market_v8.store import safe_root
from market_v9.journal import verify_run
from .report import run
def main():
    p=argparse.ArgumentParser(description="V10 offline scalping research")
    p.add_argument("--archive-root",default="history/market-v8");p.add_argument("--output-root",default="history/scalping-v10")
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("demo")
    a=sub.add_parser("scan");a.add_argument("sessions",nargs="+");a.add_argument("--confirm-authorized",action="store_true")
    a=sub.add_parser("verify");a.add_argument("run_id")
    a=p.parse_args();root=Path(a.archive_root);out=Path(a.output_root)
    if a.cmd=="demo":
        fixture_root=safe_root(root.parent/"scalping-v10-fixtures")
        fd=os.open(fixture_root/".writer.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"w") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            paths=archive_demo(fixture_root)
        result=run(paths,out)
    elif a.cmd=="scan":
        if not 1<=len(a.sessions)<=2 or len(set(a.sessions))!=len(a.sessions) or any(str(uuid.UUID(s))!=s for s in a.sessions):p.error("Use 1–2 distinct session UUIDs")
        result=run([root/s for s in a.sessions],out,a.confirm_authorized)
    else:
        if not re.fullmatch(r"[a-f0-9]{64}",a.run_id):p.error("Invalid run ID")
        result=verify_run(out/a.run_id)
        if result.get("mode")!="offline_scalping_research":raise ValueError("Not a V10 report")
    print(json.dumps(result,indent=2,allow_nan=False))
if __name__=="__main__":main()
