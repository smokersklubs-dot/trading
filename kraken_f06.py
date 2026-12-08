"""Operator-only CLI. Verify rights and file identity before use."""
import argparse,json
from quant_studio.kraken_history import initial_import,sync
from warehouse_f05 import connect
def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("import");a.add_argument("file");a.add_argument("--asset",required=True);a.add_argument("--quote",required=True);a.add_argument("--interval",type=int,required=True);a.add_argument("--sha256",required=True);a.add_argument("--license",required=True)
    a=sub.add_parser("sync");a.add_argument("parent")
    args=p.parse_args()
    result=initial_import(connect,args.file,args.asset,args.quote,args.interval,args.sha256,args.license) if args.cmd=="import" else sync(connect,args.parent)
    print(json.dumps(result,allow_nan=False,indent=2))
if __name__=="__main__":main()
