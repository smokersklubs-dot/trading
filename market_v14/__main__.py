"""Local operator CLI. Only synthetic pilot; no networking or autonomous jobs."""
import argparse,json,uuid,re,os,fcntl
from pathlib import Path
from market_v8.store import safe_root
from market_v9.journal import verify_run,digest,persist
from market_v11.fixtures import archive_demo
from .lab import prepare,analyze_prepared
from .proposals import packet,review,ROLES

def main():
    p=argparse.ArgumentParser(description="V14 synthetic research laboratory")
    p.add_argument("--archive-root",default="history/market-v8");p.add_argument("--output-root",default="history/research-v14")
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("demo")
    for cmd in ("plan","run"):
        a=sub.add_parser(cmd);a.add_argument("sessions",nargs="+")
        if cmd=="run":a.add_argument("--confirm-plan-sha",required=True)
    a=sub.add_parser("verify");a.add_argument("run_id")
    a=sub.add_parser("agent-packet");a.add_argument("run_id");a.add_argument("--role",choices=ROLES,required=True)
    a=sub.add_parser("review-proposal");a.add_argument("run_id");a.add_argument("proposal")
    a=p.parse_args();root=Path(a.archive_root);out=Path(a.output_root)
    if a.cmd=="demo":
        # Explicit demo command authorizes only the fixed fictional plan.
        fixture=safe_root(root.parent/"research-v14-fixtures")
        fd=os.open(fixture/".writer.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"w") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);paths=archive_demo(fixture)
        request,symbols,active=prepare(paths);r=persist(out,*analyze_prepared(request,symbols,active,digest(request)))
    elif a.cmd in ("plan","run"):
        if not 1<=len(a.sessions)<=2 or len(set(a.sessions))!=len(a.sessions) or any(str(uuid.UUID(s))!=s for s in a.sessions):p.error("Use 1–2 distinct UUIDs")
        request,symbols,active=prepare([root/s for s in a.sessions])
        if a.cmd=="plan":r={"plan_id":digest(request),"request":request,"human_review_required":True}
        else:r=persist(out,*analyze_prepared(request,symbols,active,a.confirm_plan_sha))
    else:
        if not re.fullmatch(r"[a-f0-9]{64}",a.run_id):p.error("Invalid run ID")
        report=verify_run(out/a.run_id)
        if report.get("mode")!="offline_strategy_research":raise ValueError("Not a V14 report")
        if a.cmd=="verify":r=report
        elif a.cmd=="agent-packet":r=packet(report,a.role)
        else:
            path=Path(a.proposal)
            if path.is_symlink() or not path.is_file() or path.stat().st_size>8192:raise ValueError("Invalid proposal file")
            r=review(json.loads(path.read_bytes()),report)
    print(json.dumps(r,indent=2,allow_nan=False))
if __name__=="__main__":main()
