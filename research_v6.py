"""Operator-run V6 CLI. All experiments are simulated; no orders or exchange keys."""
import argparse,json,hashlib
from pathlib import Path
from dataclasses import replace
from paper_engine import simulate
from quant_studio.advanced import fixture
from quant_studio.data_center import archive,load_archive,load_maketo
from quant_studio.factory import proposals,farm
from quant_studio.portfolio import intelligence,simulate_portfolio,stress,replay
from quant_studio.lab import flat,regimes
from quant_studio.research_agent import suggest,review
from quant_studio.agents import local_commentary

def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("archive");a.add_argument("csv");a.add_argument("--root",default="history/archive");a.add_argument("--source",required=True);a.add_argument("--license",required=True);a.add_argument("--interval",type=int,required=True);a.add_argument("--quote",required=True);a.add_argument("--asset",required=True)
    h=sub.add_parser("historical");h.add_argument("csv");h.add_argument("--blob",default="0dc3c851bb643ae9606f253c064d86f7e171d705")
    f=sub.add_parser("farm");f.add_argument("--root",default="history/archive");f.add_argument("--dataset");f.add_argument("--limit",type=int,default=4);f.add_argument("--workers",type=int,default=2);f.add_argument("--approved-proposal")
    g=sub.add_parser("propose");g.add_argument("--model",required=True)
    z=sub.add_parser("portfolio");z.add_argument("--root",default="history/archive");z.add_argument("--datasets",nargs="*")
    r=sub.add_parser("replay");r.add_argument("--root",default="history/archive");r.add_argument("--dataset");r.add_argument("--start",type=int,default=0);r.add_argument("--limit",type=int,default=30)
    args=p.parse_args()
    if args.cmd=="archive": result=archive(args.csv,args.root,args.source,args.license,args.interval,args.quote,args.asset)
    elif args.cmd=="historical":
        bars,meta=load_maketo(args.csv,expected_blob=args.blob)
        result={"source":meta,"simulation":simulate(bars,interval=86400000)}
    elif args.cmd=="propose":
        # Deliberately synthetic; don't send licensed real-market data to model without permission.
        bars=fixture();data=flat(bars)
        result=review(suggest(args.model,list(data),{"source":"synthetic fixture","purpose":"research hypothesis"}),data)
    elif args.cmd in {"farm","replay"}:
        if args.dataset: bars,meta=load_archive(args.root,args.dataset)
        else: bars,meta=fixture(),{"source":"synthetic fixture","interval_ms":3600000}
        interval=meta["interval_ms"]
        if args.cmd=="farm":
            if args.approved_proposal:
                raw=json.loads(Path(args.approved_proposal).read_text());candidates=[raw]
            else: candidates=proposals(args.limit)
            result={"source":meta,"candidates":candidates,"experiments":farm(bars[-5000:],candidates,interval,args.workers),
                    "warning":"Multiple hypotheses; no untouched final holdout or proof of profitability"}
        else: result={"source":meta,"frames":list(replay(bars,interval,args.start,args.limit))}
    else:
        if args.datasets:
            loaded=[load_archive(args.root,x) for x in args.datasets]
            if len({m["quote"] for _,m in loaded})!=1 or len({m["interval_ms"] for _,m in loaded})!=1: raise ValueError("Common quote and interval required")
            assets={m["asset"]:b[-5000:] for b,m in loaded};interval=loaded[0][1]["interval_ms"]
            if len(assets)!=len(loaded): raise ValueError("Duplicate asset")
            source=[m for _,m in loaded]
        else:
            a=fixture();assets={"DEMO-A":a,"DEMO-B":[replace(b,open=b.open*2,high=b.high*2,low=b.low*2,close=b.close*2) for b in a]};interval=3600000;source="synthetic fixture"
        weights={k:.5/len(assets) for k in assets}
        sim=simulate_portfolio(assets,weights,interval)
        result={"source":source,"weights":weights,"portfolio":sim,"market":intelligence(assets,interval),
                "regimes":{k:regimes(v,interval) for k,v in assets.items()},"stress":stress(assets,sim,{k:-.2 for k in assets})}
    print(json.dumps(result,allow_nan=False,indent=2))
if __name__=="__main__": main()
