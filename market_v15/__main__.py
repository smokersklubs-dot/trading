"""Explicit local operator commands. No real orders."""
import argparse,json
from .runner import serve
from .collector import capture
def main():
    p=argparse.ArgumentParser(description="V15 paced synthetic paper and separate capture")
    sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("serve")
    a.add_argument("--root",default="history/v15-private");a.add_argument("--reports",default="history/realtime-v15")
    a.add_argument("--confirm-synthetic",action="store_true");a.add_argument("--pace-ms",type=int,default=100)
    a.add_argument("--warmup-batch",type=int,default=512);a.add_argument("--paced-batch",type=int,default=2)
    a.add_argument("--max-batches",type=int);a.add_argument("--exit-on-completion",action="store_true")
    a=sub.add_parser("capture")
    a.add_argument("--root",required=True);a.add_argument("--symbol",choices=["BTC/USD","ETH/USD"],required=True)
    a.add_argument("--seconds",type=int,required=True);a.add_argument("--confirm-authorized",action="store_true")
    args=p.parse_args()
    if args.cmd=="serve":
        if not args.confirm_synthetic:p.error("Explicit synthetic replay confirmation required")
        r=serve(args.root,args.reports,args.pace_ms,args.warmup_batch,args.paced_batch,args.max_batches,not args.exit_on_completion)
    else:
        if not args.confirm_authorized:p.error("Explicit reviewed supplier authorization required")
        r=capture(args.root,args.symbol,args.seconds)
    print(json.dumps(r,indent=2,allow_nan=False))
if __name__=="__main__":main()
