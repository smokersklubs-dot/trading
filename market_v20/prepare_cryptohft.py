"""Local-only reviewed CryptoHFTData trade-file acquisition for the first V20 campaign.

Conservative Binance spot technical candidate only; NOT a source rights grant.
Arrival-time candles, not exchange candles. No orders, model calls or CI downloads.
"""
import argparse,csv,datetime as dt,hashlib,io,json,os,re,resource,shutil,stat,subprocess,tempfile,time
from decimal import Decimal as D,InvalidOperation,localcontext
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import build_opener,ProxyHandler,HTTPRedirectHandler,Request
from .__main__ import private
from .data import load
from market_v18.alpha import digest

DAY=86400
HOUR=3600
NS=1000000000
SYMBOLS={"BTC":"BTCEUR","ETH":"ETHEUR"}
VENUE="binance_spot"
MAX_FILE=64*1024*1024
MAX_DECODED=256*1024*1024
MAX_TICKS=500000
SCHEMA="v20-cryptohft-arrival-review-1"
HEADER=["timestamp","open","high","low","close","volume"]
FIELDS={"schema","provider","venue","symbols","start_day","end_day_exclusive","scope","permission_sha256","rights_review_ref","upstream_rights_reviewed","private_aggregation_permitted","units_reviewed","time_basis","cost_eur"}
DECIMAL=re.compile(r"[0-9]{1,15}(?:\.[0-9]{1,18})?\Z")
def epoch(s):
    d=dt.date.fromisoformat(s)
    if d.isoformat()!=s:raise ValueError("ISO day")
    return int(dt.datetime.combine(d,dt.time(),tzinfo=dt.timezone.utc).timestamp())
def iso(t):return dt.datetime.fromtimestamp(t,dt.timezone.utc).date().isoformat()
def sha(raw):return hashlib.sha256(raw).hexdigest()
def secure(path):
    p=private(path)
    if not p.is_dir() or stat.S_IMODE(p.stat().st_mode)&0o077:raise ValueError("Existing mode 0700 private directory required")
    return p
def file_bytes(path,budget):
    p=private(path)
    if not p.is_file() or p.stat().st_size>budget:raise ValueError("File budget")
    with p.open("rb") as f:raw=f.read(budget+1)
    if len(raw)>budget:raise ValueError("File budget")
    return raw
def validate_review(r,evidence,approved_id,now=None):
    if not isinstance(r,dict) or set(r)!=FIELDS:raise ValueError("Exact source review required")
    if (r["schema"],r["provider"],r["venue"],r["symbols"],r["scope"],r["time_basis"])!=(SCHEMA,"CryptoHFTData",VENUE,SYMBOLS,"private_offline_research","provider_received_time_ns"):
        raise ValueError("Source scope")
    if any(r[k] is not True for k in ("upstream_rights_reviewed","private_aggregation_permitted","units_reviewed")) or type(r["cost_eur"]) is not int or r["cost_eur"]!=0:raise ValueError("Actual rights and units review required")
    if not isinstance(r["rights_review_ref"],str) or not 1<=len(r["rights_review_ref"].strip())<=500:raise ValueError("Rights review reference")
    if not evidence or sha(evidence)!=r["permission_sha256"] or digest(r)!=approved_id:raise ValueError("Reviewed evidence or plan hash mismatch")
    start,end=epoch(r["start_day"]),epoch(r["end_day_exclusive"])
    now=int(time.time()) if now is None else now
    if not epoch("2025-06-29")<=start<end<=now-HOUR or (end-start)//DAY>550:raise ValueError("Completed archive range")
    # Provider documents a partial Binance spot hour on 22 September 2026,
    # backfill still planned on the checked 2026-12-07 documentation.
    if start<=epoch("2026-09-22")<end:raise ValueError("Known uncorrected trade gap; independently review a different predeclared window")
    return start,end
def decimal(s):
    if not isinstance(s,str) or not DECIMAL.fullmatch(s):raise ValueError("Exact decimal string required")
    v=D(s)
    if not D("0")<v<=D("1e12"):raise ValueError("Price/quantity range")
    return v
def aggregate_hour(rows,symbol,hour,previous_id=None):
    # Input explicitly ordered by collector receipt time then venue trade ID.
    n=0;seen=set();first_id=None;last_id=None;last_key=None;first=high=low=close=None
    late=0;volume=D(0)
    with localcontext() as ctx:
        ctx.prec=50
        for recv,trade,sym,ident,p,q in rows:
            if type(recv) is not int or not hour*NS<=recv<(hour+HOUR)*NS or type(trade) is not int or sym!=symbol or type(ident) is not int or ident<0:raise ValueError("Tick identity or timestamp")
            # Binance wire format documents milliseconds for trade_time.
            delta=recv-trade*1000000
            if not -NS<=delta<=60*NS:raise ValueError("Unreviewed timestamp unit, clock or excessive late trade")
            if trade//1000<hour:late+=1
            key=(recv,ident)
            if last_key is not None and key<=last_key:raise ValueError("Tick ordering")
            last_key=key
            if ident in seen:raise ValueError("Duplicate trade ID")
            seen.add(ident);n+=1
            if n>MAX_TICKS:raise ValueError("Tick budget")
            first_id=ident if first_id is None else min(first_id,ident)
            last_id=ident if last_id is None else max(last_id,ident)
            price,qty=decimal(p),decimal(q)
            if first is None:first=high=low=price
            high=max(high,price);low=min(low,price);close=price;volume+=qty
    if not n:raise ValueError("Empty hour; never fabricate bars")
    # Conservative candidate filter. A venue may have legitimate ID gaps;
    # reject and inspect rather than infer exchange completeness.
    if last_id-first_id+1!=n or (previous_id is not None and first_id!=previous_id+1):
        raise ValueError("Trade ID discontinuity; independent quality review required")
    return {"bar":[hour,str(first),str(high),str(low),str(close),str(volume)],"ticks":n,"first_id":first_id,"last_id":last_id,"late_from_previous_hour":late}
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError("Unexpected redirect; review documented download route")
def fetch(key):
    url="https://api.cryptohftdata.com/v1/download?"+urlencode({"file":key})
    with build_opener(ProxyHandler({}),NoRedirect()).open(Request(url,headers={"Accept":"application/octet-stream","User-Agent":"SKLUBS-private-research/1"}),timeout=45) as r:
        if r.status!=200:raise ValueError("Download status")
        raw=r.read(MAX_FILE+1)
    if not 8<=len(raw)<=MAX_FILE or raw[:4] not in (b"PAR1",bytes.fromhex("28b52ffd")):raise ValueError("Archive magic or size")
    return raw
def parquet(raw,stage):
    p=stage/"current.parquet"
    if raw[:4]==b"PAR1":
        if raw[-4:]!=b"PAR1":raise ValueError("Parquet footer")
        p.write_bytes(raw)
    else:
        zstd=shutil.which("zstd")
        if not zstd:raise ValueError("Install reviewed local zstd CLI for outer compression")
        src=stage/"current.zst";src.write_bytes(raw)
        def cap():resource.setrlimit(resource.RLIMIT_FSIZE,(MAX_DECODED,MAX_DECODED))
        with p.open("wb") as out:
            subprocess.run([zstd,"-d","-c","--",str(src)],stdout=out,stderr=subprocess.DEVNULL,check=True,timeout=60,preexec_fn=cap)
        src.unlink()
    if p.stat().st_size>MAX_DECODED:raise ValueError("Decoded file budget")
    return p
def tick_rows(p):
    # Local, reviewed package; only a fixed column query with a bound path.
    import duckdb
    if duckdb.__version__!="1.4.4":raise ValueError("Use reviewed V8 dependency duckdb==1.4.4")
    with duckdb.connect(":memory:",config={"threads":1,"memory_limit":"256MB"}) as db:
        cursor=db.execute("SELECT received_time,trade_time,symbol,trade_id,price,quantity FROM read_parquet(?) ORDER BY received_time,trade_id LIMIT ?",[str(p),MAX_TICKS+1])
        while True:
            batch=cursor.fetchmany(8192)
            if not batch:break
            yield from batch
def encode(rows):
    out=io.StringIO(newline="")
    w=csv.writer(out,lineterminator="\n");w.writerow(HEADER);w.writerows(rows)
    return out.getvalue().encode()
def put(path,raw):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
def put_json(path,obj):put(path,json.dumps(obj,indent=2,allow_nan=False).encode())
def acquire_day(root,r,day,download=fetch,read_ticks=tick_rows):
    stamp=epoch(day);start,end=epoch(r["start_day"]),epoch(r["end_day_exclusive"])
    if not start<=stamp<end:raise ValueError("Day outside approved window")
    dest=root/day
    if dest.exists():raise ValueError("Day already exists; preserve evidence")
    with tempfile.TemporaryDirectory(prefix=".day-",dir=root) as tmp:
        stage=Path(tmp)/"stage";stage.mkdir(mode=0o700)
        manifest={"schema":"v20-cryptohft-day-1","plan_id":digest(r),"day":day,"source":"operator_reviewed_cryptohft_binance_arrival","venue":VENUE,"inputs":{},"live_orders":False,"quality_certified":False}
        for asset,symbol in SYMBOLS.items():
            previous=None;records=[];bars=[]
            for h in range(24):
                key=f"{VENUE}/{day}/{h:02d}/{symbol}_trades.parquet"
                raw=download(key)
                f=parquet(raw,stage)
                v=aggregate_hour(read_ticks(f),symbol,stamp+h*HOUR,previous)
                f.unlink();previous=v["last_id"];bars.append(v.pop("bar"))
                records.append({"object":key,"download_sha256":sha(raw),"bytes":len(raw),**v})
                # Never place anonymous requests in parallel; stop on HTTP 429 or other errors.
                time.sleep(2)
            data=encode(bars);put(stage/(asset+".csv"),data)
            manifest["inputs"][asset]={"hours":records,"csv_sha256":sha(data),"first_id":records[0]["first_id"],"last_id":records[-1]["last_id"]}
        put_json(stage/"manifest.json",manifest)
        if dest.exists():raise ValueError("Destination exists")
        stage.rename(dest)
    return dest
def day_rows(path,day,asset,plan_id):
    m=json.loads(file_bytes(path/"manifest.json",256*1024))
    if m.get("schema")!="v20-cryptohft-day-1" or m.get("plan_id")!=plan_id or m.get("day")!=day or m.get("venue")!=VENUE or m.get("live_orders") is not False:raise ValueError("Day manifest identity")
    v=m["inputs"][asset];raw=file_bytes(path/(asset+".csv"),64*1024)
    if sha(raw)!=v["csv_sha256"]:raise ValueError("Day CSV hash")
    reader=csv.reader(io.StringIO(raw.decode()));rows=list(reader)
    if len(rows)!=25 or rows[0]!=HEADER:raise ValueError("Day rows")
    stamp=epoch(day)
    for h,row in enumerate(rows[1:]):
        if len(row)!=6 or row[0]!=str(stamp+h*HOUR):raise ValueError("Hour gap")
        o,hi,lo,cl,vol=map(decimal,row[1:])
        if not lo<=min(o,cl)<=max(o,cl)<=hi:raise ValueError("OHLC")
    hours=v["hours"]
    if len(hours)!=24:raise ValueError("Missing partition evidence")
    for h,x in enumerate(hours):
        key=f"{VENUE}/{day}/{h:02d}/{SYMBOLS[asset]}_trades.parquet"
        if x["object"]!=key or not re.fullmatch("[a-f0-9]{64}",x["download_sha256"]) or type(x["ticks"]) is not int or not 1<=x["ticks"]<=MAX_TICKS or x["last_id"]-x["first_id"]+1!=x["ticks"] or (h and x["first_id"]!=hours[h-1]["last_id"]+1):raise ValueError("Hour evidence")
    if v["first_id"]!=hours[0]["first_id"] or v["last_id"]!=hours[-1]["last_id"]:raise ValueError("Day ID range")
    return rows[1:],v
def assemble(root,r,interval,quality,output):
    if interval not in (60,1440):raise ValueError("Research interval")
    start,end=epoch(r["start_day"]),epoch(r["end_day_exclusive"])
    if output.exists() or not quality:raise ValueError("New output and separate reviewed data quality document required")
    plan_id=digest(r);result={"schema":"v20-cryptohft-assembly-1","plan_id":plan_id,"interval_min":interval,"quality_review_sha256":sha(quality),"source":"provider_received_time_ns","days":(end-start)//DAY,"inputs":{},"independently_certified":False,"live_orders":False}
    with tempfile.TemporaryDirectory(prefix=".assembly-",dir=output.parent) as tmp:
        stage=Path(tmp)/"stage";stage.mkdir(mode=0o700)
        for asset in SYMBOLS:
            all_rows=[];previous=None;manifests=[]
            for stamp in range(start,end,DAY):
                day=iso(stamp);path=root/day
                rows,v=day_rows(path,day,asset,plan_id)
                if previous is not None and v["first_id"]!=previous+1:raise ValueError("Cross-day trade ID gap")
                previous=v["last_id"];manifests.append(sha(file_bytes(path/"manifest.json",256*1024)))
                if interval==60:all_rows.extend(rows)
                else:
                    with localcontext() as ctx:
                        ctx.prec=50
                        all_rows.append([stamp,rows[0][1],str(max(D(x[2]) for x in rows)),str(min(D(x[3]) for x in rows)),rows[-1][4],str(sum((D(x[5]) for x in rows),D(0)))])
            data=encode(all_rows);f=stage/(asset+".csv");put(f,data)
            review={"symbol":asset,"venue":VENUE,"quote":"EUR","interval_min":interval,"format":"canonical","source":"CryptoHFTData reviewed Binance spot provider-arrival derived bars","scope":"private_offline_research","cost_eur":0,"sha256":sha(data),"reviewed":True,"permission_ref":"Operator-attested review "+r["permission_sha256"]+"; data-quality "+sha(quality)}
            validated=load(f,review,asset,interval)
            put_json(stage/(asset+".json"),review)
            result["inputs"][asset]={"rows":len(validated),"csv_sha256":sha(data),"day_manifest_sha256":manifests}
        put_json(stage/"acquisition.json",result)
        if output.exists():raise ValueError("Output exists")
        stage.rename(output)
def main():
    p=argparse.ArgumentParser(description="Private, permission-gated first historical campaign preparation")
    for key in ("review","permission-file","approved-id","root"):p.add_argument("--"+key,required=True)
    p.add_argument("--confirm-authorized",action="store_true")
    sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("day");a.add_argument("--day",required=True)
    b=sub.add_parser("assemble");b.add_argument("--interval",type=int,choices=(60,1440),required=True);b.add_argument("--quality-file",required=True);b.add_argument("--output",required=True)
    args=p.parse_args()
    if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):p.error("Real data preparation prohibited in CI")
    if not args.confirm_authorized:p.error("Actual upstream and provider rights review required; no false attestations")
    root=secure(args.root)
    r=json.loads(file_bytes(args.review,128*1024));evidence=file_bytes(args.permission_file,1024*1024)
    validate_review(r,evidence,args.approved_id)
    if args.cmd=="day":
        acquire_day(root,r,args.day);print("One private day prepared, not certified complete or approved for trading.")
    else:
        quality=file_bytes(args.quality_file,1024*1024);out=private(args.output);secure(out.parent)
        assemble(root,r,args.interval,quality,out);print("Private V20 input files assembled. No strategy run or real order.")
if __name__=="__main__":main()
