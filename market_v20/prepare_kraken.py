"""Local, operator-authorized Kraken data preparation. No network in CI or on import."""
import argparse,csv,datetime as dt,hashlib,io,json,os,tempfile,time
from pathlib import Path
from urllib.request import build_opener,HTTPRedirectHandler,Request
from .data import load,MAX_BYTES
from .__main__ import private

DAY=86400
PAIRS={"BTC":("XBTEUR",{"XXBTZEUR","XBTEUR","BTCEUR"}),"ETH":("ETHEUR",{"XETHZEUR","ETHEUR"})}
MAX_RESPONSE=2*1024*1024
def epoch(day):
    d=dt.date.fromisoformat(day)
    if d.isoformat()!=day: raise ValueError("ISO day")
    return int(dt.datetime.combine(d,dt.time(),tzinfo=dt.timezone.utc).timestamp())

def select(rows,start,end,step):
    chosen=[];expected=start;previous=None
    for row in rows:
        if len(row)!=7: raise ValueError("Native OHLCVT shape")
        ts=int(row[0])
        if str(ts)!=str(row[0]) or ts<0 or ts%step or (previous is not None and ts<=previous): raise ValueError("Native candle timestamps")
        previous=ts
        if start<=ts<end:
            if ts!=expected: raise ValueError("Missing selected candle")
            chosen.append(row);expected+=step
    if expected!=end: raise ValueError("Incomplete selected window")
    return chosen

def parse_api(raw,symbol,now):
    body=json.loads(raw)
    if not isinstance(body,dict) or body.get("error")!=[] or not isinstance(body.get("result"),dict): raise ValueError("Kraken API error")
    result=body["result"]; keys=set(result)-{"last"}
    if len(keys)!=1 or not keys<=PAIRS[symbol][1] or "last" not in result: raise ValueError("Unexpected pair")
    rows=result[next(iter(keys))]
    if not isinstance(rows,list) or not 2<=len(rows)<=720: raise ValueError("Kraken OHLC response size")
    # Kraken's last row is the current uncommitted candle. Always exclude it.
    out=[]
    for r in rows[:-1]:
        if not isinstance(r,list) or len(r)!=8 or type(r[0]) is not int or type(r[7]) is not int or r[0]+DAY>now:
            raise ValueError("Invalid closed API candle")
        out.append([r[0],*r[1:5],r[6],r[7]])
    return out

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): raise ValueError("Unexpected redirect")

def fetch_daily(symbol,start):
    url="https://api.kraken.com/0/public/OHLC?pair="+PAIRS[symbol][0]+"&interval=1440&since="+str(start)
    with build_opener(NoRedirect()).open(Request(url,headers={"Accept":"application/json","User-Agent":"SKLUBS-local-research/1"}),timeout=30) as resp:
        if resp.status!=200: raise ValueError("HTTP response")
        raw=resp.read(MAX_RESPONSE+1)
    if len(raw)>MAX_RESPONSE: raise ValueError("Response budget")
    return parse_api(raw,symbol,int(time.time())),hashlib.sha256(raw).hexdigest(),url

def read_archive(path):
    p=private(path)
    if not p.is_file() or p.stat().st_size>MAX_BYTES: raise ValueError("Archive member budget")
    raw=p.read_bytes()
    return csv.reader(io.StringIO(raw.decode("utf-8"))),hashlib.sha256(raw).hexdigest()

def encode(rows):
    stream=io.StringIO(newline="")
    csv.writer(stream,lineterminator="\n").writerows(rows)
    return stream.getvalue().encode()

def main():
    p=argparse.ArgumentParser(description="Authorized operator-only local Kraken acquisition")
    p.add_argument("--mode",choices=("daily-api","archive"),required=True)
    p.add_argument("--interval",type=int,choices=(60,1440),default=1440)
    for x in ("from-day","end-day","permission-file","output-dir"): p.add_argument("--"+x,required=True)
    p.add_argument("--btc-file");p.add_argument("--eth-file")
    p.add_argument("--confirm-authorized",action="store_true")
    a=p.parse_args()
    if not a.confirm_authorized: p.error("Obtain actual source permission and review it first")
    if a.mode=="daily-api" and (a.interval!=1440 or a.btc_file or a.eth_file): p.error("Daily API only")
    if a.mode=="archive" and not (a.btc_file and a.eth_file): p.error("Both verified native archive members required")
    permission=private(a.permission_file)
    if not permission.is_file() or not 1<=permission.stat().st_size<=1024*1024: p.error("Private permission document required")
    pref=hashlib.sha256(permission.read_bytes()).hexdigest()
    start,end=epoch(a.from_day),epoch(a.end_day);step=a.interval*60
    if not 0<start<end<=int(time.time()) or (end-start)//step>600000: p.error("Invalid completed range")
    if a.mode=="daily-api" and (end-start)//DAY>719: p.error("Daily API limit")
    dest=private(a.output_dir)
    if dest.exists() or not dest.parent.is_dir(): p.error("New directory with existing private parent required")
    with tempfile.TemporaryDirectory(prefix=".v20-",dir=dest.parent) as tmp:
        stage=Path(tmp)/"inputs";stage.mkdir(mode=0o700)
        manifest={"status":"operator_attested_scope_not_independently_verified","mode":a.mode,"interval_min":a.interval,"start":start,"end_exclusive":end,"permission_document_sha256":pref,"inputs":{},"execution_allowed":False,"promotion_allowed":False}
        for s in PAIRS:
            if a.mode=="daily-api":
                rows,raw_hash,source=fetch_daily(s,start)
                time.sleep(1)
            else:
                rows,raw_hash=read_archive(getattr(a,s.lower()+"_file"))
                source="operator_verified_kraken_ohlcvt_archive_member"
            raw=encode(select(rows,start,end,step));f=stage/(s+".csv");f.write_bytes(raw);f.chmod(0o600)
            review={"symbol":s,"venue":"kraken","quote":"EUR","interval_min":a.interval,"format":"kraken_ohlcvt","source":source,
                    "scope":"private_offline_research","cost_eur":0,"sha256":hashlib.sha256(raw).hexdigest(),"reviewed":True,
                    "permission_ref":"operator-attested written permission SHA256 "+pref}
            validated=load(f,review,s,a.interval)
            j=stage/(s+".json");j.write_text(json.dumps(review,indent=2));j.chmod(0o600)
            manifest["inputs"][s]={"raw_sha256":raw_hash,"selected_sha256":review["sha256"],"rows":len(validated)}
        m=stage/"acquisition.json";m.write_text(json.dumps(manifest,indent=2));m.chmod(0o600)
        # Exclusive destination expected, private operator-controlled parent.
        if dest.exists(): raise ValueError("Output directory exists")
        stage.rename(dest)
    print("Private input files prepared; no backtest, order or promotion.")
if __name__=="__main__":main()
