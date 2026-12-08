"""V4 CLI. Synthetic by default; optional authorized historical dataset or public feed."""
import argparse,json
from quant_studio.advanced import fixture
from quant_studio.history import load_csv,public_bars
from quant_studio.lab import ranking,regimes,optimize,CATALOG
from quant_studio.agents import diagnostics,local_commentary

def main():
    p=argparse.ArgumentParser()
    group=p.add_mutually_exclusive_group()
    group.add_argument("--csv"); group.add_argument("--public",action="store_true")
    p.add_argument("--source");p.add_argument("--interval",type=int,default=3600000)
    p.add_argument("--model");args=p.parse_args()
    if args.csv:
        if not args.source: p.error("--source required")
        bars,source=load_csv(args.csv,args.source,args.interval)
    elif args.public: bars,source=public_bars()
    else: bars,source=fixture(),{"source":"synthetic fixture","interval_ms":3600000}
    interval=source["interval_ms"]
    rows=ranking(bars,interval)
    a=diagnostics(rows,source)
    result={"provenance":source,"ranking_descriptive_not_selection":rows,"regimes":regimes(bars,interval),"diagnostics":a}
    if len(bars)>=120:
        entry,exit=CATALOG["zscore_reversion"]
        result["optimization"]=optimize(bars,entry,exit,interval=interval)
    if args.model:
        from quant_studio.data_rights import ai_permission
        if args.csv or args.public:
            ai_permission({"source":"external data"})
        result["agents"]=[local_commentary(role,a,args.model) for role in ("research","error_analysis")]
    print(json.dumps(result,allow_nan=False,indent=2))
if __name__=="__main__": main()
