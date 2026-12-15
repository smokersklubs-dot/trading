"""Local-only, owner-gated Binance Vision spot kline acquisition for private offline backtests.

Data licence: Binance Vision Dataset Terms v1.0 (2026-08-26), CC BY-NC-SA 4.0. Permitted
use here is "algorithmic historical backtesting for purely personal non-production
research" (terms 4.1). Never live/paper-robot input, real orders, signal distribution,
commercial use or redistribution (terms 4.2-4.5). No CI download; outputs stay outside Git.
The review record is an operator attestation, not an automated licence verifier.
See docs/final-acceptance/BINANCE-VISION-PLAN.md.
"""
import argparse,csv,datetime as dt,hashlib,io,json,os,re,stat,tempfile,time,zipfile
from decimal import Decimal as D
from pathlib import Path
from urllib.request import build_opener,ProxyHandler,HTTPRedirectHandler,Request
from .__main__ import private
from .data import load
from market_v18.alpha import digest

SCHEMA="v20-binance-vision-review-1"
PROVIDER="Binance Vision"
VENUE="binance_spot"
SYMBOLS={"BTC":"BTCEUR","ETH":"ETHEUR"}
INTERVALS={"1h":60,"1d":1440}
TERMS_VERSION="Binance Vision Dataset Terms 1.0 2026-08-26"
BASE="https://data.binance.vision/data/spot/monthly/klines/"
MAX_ZIP=16*1024*1024
MAX_CSV=64*1024*1024
MAX_MONTHS=24
MICRO_FROM="2025-01"  # Binance documents microsecond SPOT timestamps from 2025-01-01.
HEADER=["timestamp","open","high","low","close","volume"]
VISION_HEADER=["open_time","open","high","low","close","volume","close_time","quote_volume","count","taker_buy_volume","taker_buy_quote_volume","ignore"]
FIELDS={"schema","provider","venue","symbols","interval","start_month","end_month_exclusive","scope","terms_version","terms_sha256","permission_sha256","rights_review_ref","noncommercial_accepted","no_live_use_accepted","no_redistribution_accepted","geography_reviewed","cost_eur"}
DECIMAL=re.compile(r"[0-9]{1,15}(?:\.[0-9]{1,18})?\Z")
MONTH=re.compile(r"20[0-9]{2}-(0[1-9]|1[0-2])\Z")

def sha(raw):return hashlib.sha256(raw).hexdigest()
def month_start(m):
    if not isinstance(m,str) or not MONTH.fullmatch(m):raise ValueError("Month YYYY-MM")
    y,mo=map(int,m.split("-"))
    return int(dt.datetime(y,mo,1,tzinfo=dt.timezone.utc).timestamp())
def next_month(m):
    y,mo=map(int,m.split("-"));y,mo=(y+1,1) if mo==12 else (y,mo+1)
    return f"{y:04d}-{mo:02d}"
def months(r):
    out=[];m=r["start_month"]
    while m!=r["end_month_exclusive"]:
        out.append(m);m=next_month(m)
        if len(out)>MAX_MONTHS:raise ValueError("Month window budget")
    return out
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
def validate_review(r,evidence,terms,approved_id,now=None):
    if not isinstance(r,dict) or set(r)!=FIELDS:raise ValueError("Exact source review required")
    if (r["schema"],r["provider"],r["venue"],r["symbols"],r["scope"],r["terms_version"])!=(SCHEMA,PROVIDER,VENUE,SYMBOLS,"private_offline_research",TERMS_VERSION):
        raise ValueError("Source scope or terms version")
    if r["interval"] not in INTERVALS:raise ValueError("Research interval")
    if any(r[k] is not True for k in ("noncommercial_accepted","no_live_use_accepted","no_redistribution_accepted","geography_reviewed")):
        raise ValueError("Actual owner rights decision required")
    if type(r["cost_eur"]) is not int or r["cost_eur"]!=0:raise ValueError("No paid data")
    if not isinstance(r["rights_review_ref"],str) or not 1<=len(r["rights_review_ref"].strip())<=500:raise ValueError("Rights review reference")
    if not evidence or sha(evidence)!=r["permission_sha256"]:raise ValueError("Owner decision evidence hash mismatch")
    if not terms or sha(terms)!=r["terms_sha256"]:raise ValueError("Reviewed terms copy hash mismatch")
    if digest(r)!=approved_id:raise ValueError("Approved plan hash mismatch")
    start,end=month_start(r["start_month"]),month_start(r["end_month_exclusive"])
    now=int(time.time()) if now is None else now
    # Monthly archives appear on the first Monday of the next month; wait at least 8 days.
    if not month_start("2017-01")<=start<end<=now-8*86400:raise ValueError("Completed archive window")
    months(r)
    return start,end
def decimal(s):
    if not isinstance(s,str) or not DECIMAL.fullmatch(s):raise ValueError("Exact decimal string required")
    v=D(s)
    if not D("0")<=v<=D("1e12"):raise ValueError("Price/quantity range")
    return v
def checksum_digest(raw,name):
    text=raw.decode("ascii").strip()
    m=re.fullmatch(r"([0-9a-f]{64}) [ *]?(\S+)",text)
    if not m or m.group(2)!=name:raise ValueError("CHECKSUM format or file name")
    return m.group(1)
def unzip(raw,name):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        info=z.infolist()
        if len(info)!=1 or info[0].filename!=name or info[0].is_dir() or info[0].file_size>MAX_CSV:raise ValueError("Archive member")
        with z.open(info[0]) as f:data=f.read(MAX_CSV+1)
    if len(data)>MAX_CSV:raise ValueError("Decoded file budget")
    return data
def parse_month(data,month,interval):
    """Exchange open-time klines -> canonical rows; complete, contiguous, no zero-trade bar."""
    step=INTERVALS[interval]*60;start=month_start(month);end=month_start(next_month(month))
    unit=1000000 if month>=MICRO_FROM else 1000
    rows=list(csv.reader(io.StringIO(data.decode("ascii"))))
    if rows and rows[0]==VISION_HEADER:rows=rows[1:]
    if len(rows)!=(end-start)//step:raise ValueError("Missing or extra bars; never fabricate")
    out=[]
    for i,row in enumerate(rows):
        if len(row)!=12:raise ValueError("Kline row shape")
        ts=start+i*step
        if row[0]!=str(ts*unit) or row[6]!=str((ts+step)*unit-1):raise ValueError("Unreviewed timestamp unit, gap or misaligned bar")
        o,h,l,c,v=map(decimal,row[1:6])
        if not row[8].isdigit() or int(row[8])<1 or v<=0:raise ValueError("Zero-trade bar; inspect instead of filling")
        if not D("0")<l<=min(o,c)<=max(o,c)<=h:raise ValueError("Invalid OHLC")
        out.append([ts,*row[1:6]])
    return out
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError("Unexpected redirect; review documented download route")
def fetch(path,budget):
    if not re.fullmatch(r"[A-Z]{6,12}/1[hd]/[A-Z]{6,12}-1[hd]-20[0-9]{2}-[01][0-9]\.zip(\.CHECKSUM)?",path):raise ValueError("Object path")
    with build_opener(ProxyHandler({}),NoRedirect()).open(Request(BASE+path,headers={"User-Agent":"SKLUBS-private-research/1"}),timeout=60) as r:
        if r.status!=200:raise ValueError("Download status")
        raw=r.read(budget+1)
    if not 1<=len(raw)<=budget:raise ValueError("Download size")
    return raw
def encode(rows):
    out=io.StringIO(newline="");w=csv.writer(out,lineterminator="\n");w.writerow(HEADER);w.writerows(rows)
    return out.getvalue().encode()
def put(path,raw):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
def put_json(path,obj):put(path,json.dumps(obj,indent=2,allow_nan=False).encode())
def acquire_month(root,r,month,download=fetch,pause=2):
    if month not in months(r):raise ValueError("Month outside approved window")
    dest=root/month
    if dest.exists():raise ValueError("Month already exists; preserve evidence")
    interval=r["interval"]
    with tempfile.TemporaryDirectory(prefix=".month-",dir=root) as tmp:
        stage=Path(tmp)/"stage";stage.mkdir(mode=0o700)
        manifest={"schema":"v20-binance-vision-month-1","plan_id":digest(r),"month":month,"interval":interval,"venue":VENUE,"terms_version":TERMS_VERSION,"downloaded_at":dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),"inputs":{},"live_orders":False,"quality_certified":False}
        for asset,symbol in SYMBOLS.items():
            name=f"{symbol}-{interval}-{month}"
            obj=f"{symbol}/{interval}/{name}.zip"
            # Serial, slow and stop on any error or HTTP 429 (terms 7.1-7.2).
            check=download(obj+".CHECKSUM",1024);time.sleep(pause)
            raw=download(obj,MAX_ZIP);time.sleep(pause)
            if sha(raw)!=checksum_digest(check,name+".zip"):raise ValueError("Archive CHECKSUM mismatch")
            data=encode(parse_month(unzip(raw,name+".csv"),month,interval))
            put(stage/(name+".zip"),raw);put(stage/(name+".zip.CHECKSUM"),check);put(stage/(asset+".csv"),data)
            manifest["inputs"][asset]={"object":obj,"zip_sha256":sha(raw),"csv_sha256":sha(data),"bars":data.count(b"\n")-1}
        put_json(stage/"manifest.json",manifest)
        if dest.exists():raise ValueError("Destination exists")
        stage.rename(dest)
    return dest
def month_rows(path,month,asset,r):
    m=json.loads(file_bytes(path/"manifest.json",64*1024))
    if m.get("schema")!="v20-binance-vision-month-1" or m.get("plan_id")!=digest(r) or m.get("month")!=month or m.get("venue")!=VENUE or m.get("interval")!=r["interval"] or m.get("live_orders") is not False:
        raise ValueError("Month manifest identity")
    v=m["inputs"][asset];raw=file_bytes(path/(asset+".csv"),MAX_CSV)
    if sha(raw)!=v["csv_sha256"]:raise ValueError("Month CSV hash")
    name=f"{SYMBOLS[asset]}-{r['interval']}-{month}.zip"
    if sha(file_bytes(path/name,MAX_ZIP))!=v["zip_sha256"]:raise ValueError("Raw archive hash")
    rows=list(csv.reader(io.StringIO(raw.decode())))
    if not rows or rows[0]!=HEADER:raise ValueError("Month rows")
    return rows[1:],sha(file_bytes(path/"manifest.json",64*1024))
def assemble(root,r,quality,output):
    if output.exists() or not quality:raise ValueError("New output and separate reviewed data quality document required")
    step=INTERVALS[r["interval"]]*60
    result={"schema":"v20-binance-vision-assembly-1","plan_id":digest(r),"interval":r["interval"],"terms_version":TERMS_VERSION,"licence":"CC BY-NC-SA 4.0; private offline backtest only","quality_review_sha256":sha(quality),"inputs":{},"independently_certified":False,"live_orders":False}
    with tempfile.TemporaryDirectory(prefix=".assembly-",dir=output.parent) as tmp:
        stage=Path(tmp)/"stage";stage.mkdir(mode=0o700)
        for asset in SYMBOLS:
            rows=[];manifests=[]
            for month in months(r):
                part,msha=month_rows(root/month,month,asset,r);manifests.append(msha)
                if rows and part and int(part[0][0])!=int(rows[-1][0])+step:raise ValueError("Cross-month gap")
                rows.extend(part)
            data=encode(rows);f=stage/(asset+".csv");put(f,data)
            review={"symbol":asset,"venue":VENUE,"quote":"EUR","interval_min":INTERVALS[r["interval"]],"format":"canonical","source":"Binance Vision spot klines (CC BY-NC-SA 4.0, private offline backtest only)","scope":"private_offline_research","cost_eur":0,"sha256":sha(data),"reviewed":True,"permission_ref":"Owner decision "+r["permission_sha256"]+"; terms "+r["terms_sha256"]+"; data-quality "+sha(quality)}
            validated=load(f,review,asset,INTERVALS[r["interval"]])
            put_json(stage/(asset+".json"),review)
            result["inputs"][asset]={"rows":len(validated),"csv_sha256":sha(data),"month_manifest_sha256":manifests}
        put_json(stage/"acquisition.json",result)
        if output.exists():raise ValueError("Output exists")
        stage.rename(output)
def main():
    p=argparse.ArgumentParser(description="Private, owner-gated Binance Vision kline preparation for offline backtests only")
    for key in ("review","permission-file","terms-file","approved-id","root"):p.add_argument("--"+key,required=True)
    p.add_argument("--confirm-authorized",action="store_true")
    sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("month");a.add_argument("--month",required=True)
    b=sub.add_parser("assemble");b.add_argument("--quality-file",required=True);b.add_argument("--output",required=True)
    args=p.parse_args()
    if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):p.error("Real data preparation prohibited in CI")
    if not args.confirm_authorized:p.error("Actual owner rights decision required; no false attestations")
    root=secure(args.root)
    r=json.loads(file_bytes(args.review,64*1024))
    validate_review(r,file_bytes(args.permission_file,1024*1024),file_bytes(args.terms_file,8*1024*1024),args.approved_id)
    if args.cmd=="month":
        acquire_month(root,r,args.month);print("One private month prepared; not certified complete, not for live or paper-robot use.")
    else:
        quality=file_bytes(args.quality_file,1024*1024);out=private(args.output);secure(out.parent)
        assemble(root,r,quality,out);print("Private offline backtest inputs assembled. No strategy run, no order.")
if __name__=="__main__":main()
