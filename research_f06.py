"""Operator research gate for an explicitly authorized local development CSV."""
import argparse,json
from pathlib import Path
from quant_studio.warehouse import read_csv,read_file
from quant_studio.experiment_gate import prepare,execute

def main():
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["prepare","run"])
    p.add_argument("--proposal",required=True);p.add_argument("--csv",required=True)
    p.add_argument("--interval",type=int,required=True);p.add_argument("--cutoff",type=int,required=True)
    p.add_argument("--permission",required=True);p.add_argument("--approval")
    a=p.parse_args()
    if not a.permission.strip():p.error("Verified research-use reference required")
    spec=json.loads(Path(a.proposal).read_text());bars=read_csv(read_file(a.csv),a.interval)
    # Require operator to provide an already-separated development file; no evaluation rows accepted.
    if bars[-1].ts+a.interval!=a.cutoff:p.error("Development file must end immediately before exclusive cutoff")
    if a.mode=="prepare":
        _,request=prepare(spec,bars,a.interval,a.cutoff)
        result={"request":request,"operator_reference":"","decision":"pending"}
    else:
        if not a.approval:p.error("Explicit operator approval file required")
        approval=json.loads(Path(a.approval).read_text())
        result=execute(spec,bars,a.interval,a.cutoff,approval)
    print(json.dumps(result,indent=2,allow_nan=False))
if __name__=="__main__":main()
