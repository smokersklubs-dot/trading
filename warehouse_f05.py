"""Operator CLI; PostgreSQL connection comes from local DATABASE_URL."""
import argparse,hashlib,json
from quant_studio import warehouse as w
from quant_studio.warehouse_report import compare

def connect():
    import os,psycopg
    return psycopg.connect(os.environ["DATABASE_URL"],connect_timeout=5)

def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("import");a.add_argument("csv");a.add_argument("--asset",required=True);a.add_argument("--quote",required=True);a.add_argument("--venue",required=True);a.add_argument("--interval",type=int,required=True);a.add_argument("--source",required=True);a.add_argument("--license",required=True);a.add_argument("--permission",required=True);a.add_argument("--volume-unit",choices=["base","quote","reported_unknown"],required=True)
    a=sub.add_parser("append");a.add_argument("id");a.add_argument("csv");a.add_argument("--permission",required=True)
    a=sub.add_parser("resample");a.add_argument("id");a.add_argument("--interval",type=int,required=True)
    a=sub.add_parser("verify");a.add_argument("id")
    sub.add_parser("catalog")
    a=sub.add_parser("compare");a.add_argument("ids",nargs="+")
    args=p.parse_args()
    if args.cmd=="import":
        raw=w.read_file(args.csv);bars=w.read_csv(raw,args.interval)
        ident,data,meta=w.snapshot(bars,asset=args.asset,quote=args.quote,venue=args.venue,interval=args.interval,
            source=args.source,license_ref=args.license,permission_ref=args.permission,volume_unit=args.volume_unit,raw_sha256=hashlib.sha256(raw).hexdigest())
        w.put(connect,ident,data,meta);result={"id":ident,**meta}
    elif args.cmd in {"append","resample"}:
        old,m=w.get(connect,args.id)
        interval=m["interval_ms"]
        if args.cmd=="append":
            if args.permission!=m["permission_ref"]:raise ValueError("Confirm same source and permission for append; otherwise import a separate series")
            raw=w.read_file(args.csv);bars=w.combine(old,w.read_csv(raw,interval),interval);digest=hashlib.sha256(raw).hexdigest()
        else:
            bars=w.resample(old,interval,args.interval);interval=args.interval;digest=None
        ident,data,meta=w.snapshot(bars,asset=m["asset"],quote=m["quote"],venue=m["venue"],interval=interval,source=m["source"],
            license_ref=m["license_ref"],permission_ref=m["permission_ref"],volume_unit=m["volume_unit"],parent=args.id,raw_sha256=digest)
        w.put(connect,ident,data,meta);result={"id":ident,**meta}
    elif args.cmd=="verify":
        _,m=w.get(connect,args.id);result={"verified":True,"id":args.id,**m}
    elif args.cmd=="catalog":result=w.catalog(connect)
    else:
        items=[]
        for i in args.ids:
            bars,m=w.get(connect,i);items.append((i,bars,m))
        result=compare(items)
    print(json.dumps(result,allow_nan=False,indent=2))
if __name__=="__main__":main()
