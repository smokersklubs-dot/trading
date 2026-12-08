"""Operator CLI; bounded offline analysis only."""
import argparse,json,uuid,os,fcntl
from pathlib import Path
from .fixtures import archive_demo,START
from .journal import run,verify_run
from market_v8.events import NS
from market_v8.store import safe_root
def main():
    p=argparse.ArgumentParser(description="V9 offline opportunity scanner")
    p.add_argument("--archive-root",default="history/market-v8")
    p.add_argument("--output-root",default="history/opportunity-v9")
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("demo")
    a=sub.add_parser("scan");a.add_argument("sessions",nargs="+");a.add_argument("--as-of-ns",type=int);a.add_argument("--confirm-authorized",action="store_true")
    a=sub.add_parser("verify");a.add_argument("run_id")
    args=p.parse_args()
    root=Path(args.archive_root);out=Path(args.output_root)
    if args.command=="demo":
        # Separate demo archive; never pollute operator's actual V8 capture catalog.
        fixture_root=safe_root(root.parent/"opportunity-v9-fixtures")
        fd=os.open(fixture_root/".writer.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"w") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            paths=archive_demo(fixture_root)
        result=run(paths,out,START+54*NS+500_000_000)
    elif args.command=="scan":
        if not 1<=len(args.sessions)<=2 or len(set(args.sessions))!=len(args.sessions) or any(str(uuid.UUID(s))!=s for s in args.sessions):p.error("Use 1–2 distinct capture UUIDs")
        result=run([root/s for s in args.sessions],out,args.as_of_ns,args.confirm_authorized)
    else:
        import re
        if not re.fullmatch(r"[a-f0-9]{64}",args.run_id):p.error("Invalid run ID")
        result=verify_run(out/args.run_id)
    print(json.dumps(result,indent=2,allow_nan=False))
if __name__=="__main__":main()
