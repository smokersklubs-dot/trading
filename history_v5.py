"""Offline authorized history manifest and multi-dataset CLI."""
import argparse,csv,json,hashlib
from pathlib import Path
from quant_studio.adapters import freqtrade_json,talib_audit
from quant_studio.history import load_csv
from quant_studio.walkforward import compare_datasets

def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="cmd",required=True)
    c=sub.add_parser("convert-freqtrade"); c.add_argument("input");c.add_argument("output");c.add_argument("--source",required=True);c.add_argument("--interval",type=int,required=True)
    a=sub.add_parser("compare");a.add_argument("manifest",nargs="+")
    t=sub.add_parser("talib-audit");t.add_argument("manifest")
    args=p.parse_args()
    if args.cmd=="convert-freqtrade":
        if not args.source.strip(): p.error("source required")
        bars=freqtrade_json(args.input,args.interval)
        target=Path(args.output)
        if target.suffix!=".csv": p.error("output must end in .csv")
        manifest=target.with_suffix(".json")
        if target.exists() or manifest.exists(): p.error("output already exists")
        with target.open("x",newline="") as f:
            w=csv.writer(f);w.writerow(["ts","open","high","low","close","volume"])
            for b in bars: w.writerow([b.ts,b.open,b.high,b.low,b.close,b.volume])
        manifest.write_text(json.dumps({"file":target.name,"source":args.source,"interval_ms":args.interval,"original_sha256":hashlib.sha256(Path(args.input).read_bytes()).hexdigest()},indent=2))
    else:
        def load(m):
            path=Path(m); cfg=json.loads(path.read_text())
            if Path(cfg["file"]).name!=cfg["file"]: raise ValueError("Invalid manifest filename")
            bars,meta=load_csv(path.parent/cfg["file"],cfg["source"],cfg["interval_ms"])
            return path.stem,bars,meta
        if args.cmd=="talib-audit":
            _,bars,meta=load(args.manifest)
            print(json.dumps({"source":meta,"audit":talib_audit(bars[-5000:])},allow_nan=False,indent=2))
        else:
            loaded=[load(m) for m in args.manifest]
            entry={"mode":"all","rules":[["ZScore","<",-1.5]]};exit={"mode":"all","rules":[["ZScore",">",0]]}
            result=compare_datasets([(label,bars[-5000:],meta["interval_ms"]) for label,bars,meta in loaded],entry,exit)
            print(json.dumps({"provenance":[{"id":label,**meta,"sample_first":bars[-5000].ts if len(bars)>=5000 else bars[0].ts} for label,bars,meta in loaded],"comparison":result},allow_nan=False,indent=2))
if __name__=="__main__": main()
