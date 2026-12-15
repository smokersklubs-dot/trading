"""Run the tournament with operator-reviewed private local CSVs only."""
import argparse,json,os
from pathlib import Path
from market_v18.alpha import digest
from .tournament import make_plan,run
from .data import load

def private(path):
    original=Path(path).expanduser()
    if original.is_symlink(): raise ValueError("Symlink input/output refused")
    p=original.resolve()
    repo=Path(__file__).resolve().parents[1]
    if p==repo or repo in p.parents: raise ValueError("Real data/reports outside repository required")
    return p
def read(path):
    p=private(path)
    if not p.is_file() or p.stat().st_size>128*1024: raise ValueError("JSON budget")
    return json.loads(p.read_bytes())
def write(path,result):
    p=private(path)
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w") as f: json.dump(result,f,indent=2,allow_nan=False)
def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("plan")
    for x in ("review-btc","review-eth","output"): a.add_argument("--"+x,required=True)
    for x in ("interval","start","split","end","prior-trials"): a.add_argument("--"+x,type=int,required=True)
    a.add_argument("--fee-bps",type=int,required=True)
    a.add_argument("--slippage-bps",type=int,required=True)
    a.add_argument("--cost-reference",required=True)
    a.add_argument("--additional-planned-trials",type=int,default=0)
    for x in ("trend-days","risk-bps","stop-atr-x10"): a.add_argument("--"+x,type=int)
    b=sub.add_parser("run")
    for x in ("plan","approved-id","btc","eth","output"): b.add_argument("--"+x,required=True)
    b.add_argument("--confirm-reviewed",action="store_true")
    args=parser.parse_args()
    if args.cmd=="plan":
        given=[args.trend_days,args.risk_bps,args.stop_atr_x10]
        if any(x is not None for x in given) and None in given: parser.error("Risk profile needs --trend-days, --risk-bps and --stop-atr-x10 together")
        profile=None if given[0] is None else {"trend_days":given[0],"risk_bps":given[1],"stop_atr_x10":given[2]}
        p=make_plan({"BTC":read(args.review_btc),"ETH":read(args.review_eth)},args.interval,args.start,args.split,args.end,args.prior_trials,cost_bps=(args.fee_bps,args.slippage_bps),cost_reference=args.cost_reference,additional_planned_trials=args.additional_planned_trials,profile=profile)
        write(args.output,p); print(digest(p))
    else:
        if not args.confirm_reviewed: parser.error("Operator rights and plan review required")
        p=read(args.plan)
        if digest(p)!=args.approved_id: parser.error("Plan hash mismatch")
        series={s:load(private(getattr(args,s.lower())),p["source_records"][s],s,p["interval_min"]) for s in ("BTC","ETH")}
        write(args.output,run(p,args.approved_id,series))
if __name__=="__main__": main()
