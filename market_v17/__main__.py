"""Operator-only research. News fetch is explicit, free, and separately reviewed."""
import argparse,json,re,time
from pathlib import Path
from market_v9.journal import persist,verify_run
from .sources import CATALOG,read_sample
from .flow import Flow
from .learning import analyze
from .news import FEEDS,Journal,collect_once

def read_json(path):
    p=Path(path)
    if p.is_symlink() or not p.is_file() or p.stat().st_size>8192:raise ValueError("Review record budget")
    return json.loads(p.read_bytes())
def inspect_sample(path,meta):
    f=Flow();last=None
    for e in read_sample(path,meta):f.consume(e);last=e["recv_ns"]
    if last is None:raise ValueError("Empty file")
    return {"mode":"local_reviewed_sample_inspection","source":"tardis_sample","file_sha256":meta["file_sha256"],
        "dataset":meta["dataset"],"venue":meta["venue"],"instrument":meta["instrument"],
        "counts":f.counts,"last":f.snapshot(last),"execution_allowed":False,"promotion_allowed":False,"live_orders":False,
        "note":"Local inspection only; no cross-file merge, model training, provider rights verification or real execution."}
def main():
    p=argparse.ArgumentParser(description="V17 free data / optional paid AI research")
    p.add_argument("--output-root",default="history/intelligence-v17")
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("sources");sub.add_parser("demo")
    a=sub.add_parser("verify");a.add_argument("run_id")
    a=sub.add_parser("inspect-sample");a.add_argument("csv");a.add_argument("--rights-record",required=True);a.add_argument("--confirm-reviewed",action="store_true")
    a=sub.add_parser("news-fetch");a.add_argument("source",choices=list(FEEDS));a.add_argument("--rights-record",required=True);a.add_argument("--journal",required=True);a.add_argument("--user-agent",required=True);a.add_argument("--confirm-reviewed",action="store_true")
    a=sub.add_parser("news-asof");a.add_argument("--journal",required=True);a.add_argument("--cutoff-ns",type=int,required=True)
    a=p.parse_args()
    if a.cmd=="sources":r={"market":CATALOG,"official_news":FEEDS,"paid_ai_budget":"owner-approved separately","paid_data_api":False}
    elif a.cmd=="demo":r=persist(a.output_root,*analyze())
    elif a.cmd=="verify":
        if not re.fullmatch(r"[a-f0-9]{64}",a.run_id):p.error("Invalid run ID")
        r=verify_run(Path(a.output_root)/a.run_id)
        if r.get("mode")!="offline_market_intelligence":raise ValueError("Not a V17 report")
    elif a.cmd=="inspect-sample":
        if not a.confirm_reviewed:p.error("Confirm reviewed sample rights")
        r=inspect_sample(a.csv,read_json(a.rights_record))
    elif a.cmd=="news-fetch":
        if not a.confirm_reviewed:p.error("Confirm reviewed news rights")
        with Journal(a.journal) as j:r=collect_once(j,a.source,read_json(a.rights_record),a.user_agent)
    else:
        if not Path(a.journal).is_file():raise ValueError("Existing journal required")
        with Journal(a.journal) as j:r={"cutoff_ns":str(a.cutoff_ns),"metadata":j.asof(a.cutoff_ns),"execution_allowed":False}
    print(json.dumps(r,indent=2,allow_nan=False))
if __name__=="__main__":main()
