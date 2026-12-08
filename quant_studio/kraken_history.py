"""Permission-gated import of Kraken OHLCVT archives and incremental REST refresh.
No credential handling, no order endpoints. No gap filling.
"""
import csv,io,json,hashlib,time
from urllib.request import Request,urlopen
from urllib.parse import urlencode
from .advanced import Bar
from .warehouse import check,combine,snapshot,put,get,read_file,MAX_ROWS,MAX_BYTES
from .data_rights import market_permission

PAIRS={("BTC","USD"):"XXBTZUSD",("ETH","USD"):"XETHZUSD",("LTC","USD"):"XLTCZUSD",
       ("BTC","EUR"):"XXBTZEUR",("ETH","EUR"):"XETHZEUR",("LTC","EUR"):"XLTCZEUR"}
INTERVALS={3600000:60,14400000:240}
SOURCE="Kraken official OHLCVT archive and closed public REST OHLC"
def pair_code(asset,quote,interval):
    if (asset,quote) not in PAIRS or interval not in INTERVALS:raise ValueError("Unsupported pair or interval")
    return PAIRS[asset,quote]
def normalize_archive(raw,interval,now_ms=None):
    if len(raw)>MAX_BYTES:raise ValueError("File too large")
    bars=[]
    for row in csv.reader(io.StringIO(raw.decode("utf-8-sig"))):
        if len(row)!=7 or len(bars)>=MAX_ROWS:raise ValueError("Expected headerless timestamp,open,high,low,close,volume,trades")
        trades=int(row[6])
        if trades<=0:raise ValueError("Expected traded interval")
        bars.append(Bar(int(row[0])*1000,*(float(x) for x in row[1:6])))
    check(bars,interval,now_ms)
    return bars
def normalize_rest(raw,pair,interval,now_ms):
    obj=json.loads(raw)
    if obj.get("error") or not isinstance(obj.get("result"),dict):raise ValueError("Kraken response error")
    result=obj["result"]
    if set(result)!={pair,"last"}:raise ValueError("Unexpected returned pair")
    rows=result[pair]
    if not isinstance(rows,list) or not 2<=len(rows)<=720:raise ValueError("Invalid REST OHLC rows")
    bars=[]
    # Kraken always includes a final uncommitted candle. Never use it.
    for row in rows[:-1]:
        if len(row)!=8 or int(row[7])<=0:raise ValueError("Invalid OHLC row")
        bars.append(Bar(int(row[0])*1000,float(row[1]),float(row[2]),float(row[3]),float(row[4]),float(row[6])))
    check(bars,interval,now_ms)
    if now_ms-(bars[-1].ts+interval)>2*interval:raise ValueError("Stale REST history")
    return bars
def initial_import(connect,path,asset,quote,interval,expected_sha256,license_ref):
    permission=market_permission("kraken")
    pair_code(asset,quote,interval)
    raw=read_file(path);digest=hashlib.sha256(raw).hexdigest()
    if digest!=expected_sha256:raise ValueError("Input file checksum mismatch")
    bars=normalize_archive(raw,interval)
    ident,data,meta=snapshot(bars,asset=asset,quote=quote,venue="Kraken",interval=interval,source=SOURCE,
         license_ref=license_ref,permission_ref=permission,volume_unit="base",raw_sha256=digest)
    put(connect,ident,data,meta)
    return {"id":ident,**meta}
def sync(connect,parent):
    permission=market_permission("kraken") # Must happen before any network call.
    old,m=get(connect,parent)
    if m["venue"]!="Kraken" or m["source"]!=SOURCE or m["permission_ref"]!=permission or m["volume_unit"]!="base":
        raise ValueError("Source/permission mismatch; refuse append")
    interval=m["interval_ms"];pair=pair_code(m["asset"],m["quote"],interval)
    now=int(time.time()*1000)
    # Request a small overlap. Older gaps cannot be paginated away using this endpoint.
    query=urlencode({"pair":pair,"interval":INTERVALS[interval],"since":max(0,(old[-1].ts-2*interval)//1000)})
    req=Request("https://api.kraken.com/0/public/OHLC?"+query,headers={"Accept":"application/json","User-Agent":"SKLUBS approved research import"})
    with urlopen(req,timeout=20) as r:raw=r.read(2_000_001)
    if len(raw)>2_000_000:raise ValueError("REST response too large")
    new=normalize_rest(raw,pair,interval,now)
    if not any(b.ts==old[-1].ts for b in new):raise ValueError("No matching overlap; obtain an authorized archive update first")
    bars=combine(old,new,interval)
    if bars==old:return {"id":parent,**m,"unchanged":True}
    ident,data,meta=snapshot(bars,asset=m["asset"],quote=m["quote"],venue=m["venue"],interval=interval,source=SOURCE,
         license_ref=m["license_ref"],permission_ref=permission,volume_unit="base",parent=parent,raw_sha256=hashlib.sha256(raw).hexdigest())
    put(connect,ident,data,meta)
    return {"id":ident,**meta,"unchanged":False}
