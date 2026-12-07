import argparse,json,os,fcntl
from pathlib import Path
from .events import SYMBOLS
from .pipeline import demo,summarize,safe_root
from .collector import collect,require_permission

def main():
    p=argparse.ArgumentParser(description="V8 market data capture; no orders")
    p.add_argument("--root",default="history/market-v8")
    sub=p.add_subparsers(dest="command",required=True)
    for name in ("demo","collect"):
        a=sub.add_parser(name);a.add_argument("--symbol",choices=SYMBOLS,required=True)
        if name=="collect":
            a.add_argument("--seconds",type=int,default=60);a.add_argument("--confirm-authorized",action="store_true")
    a=sub.add_parser("verify");a.add_argument("session")
    a=p.parse_args()
    if a.command=="collect":
        if not a.confirm_authorized:p.error("Explicit authorized capture review required")
        require_permission() # before directory writes or network
    root=safe_root(a.root)
    fd=os.open(root/".writer.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if a.command=="demo":r=demo(root,a.symbol)
        elif a.command=="collect":r=collect(root,a.symbol,a.seconds)
        else:
            import uuid
            if str(uuid.UUID(a.session))!=a.session:p.error("Invalid session UUID")
            r=summarize(root/a.session)
    print(json.dumps(r,allow_nan=False,indent=2))
if __name__=="__main__":main()
