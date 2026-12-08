"""Bounded local OHLCVT import. No download, no AI/data sharing."""
import csv,hashlib,math,time,io
from pathlib import Path
INTERVALS=(1,5,15,60,240,1440)
MAX_ROWS=600000
MAX_BYTES=128*1024*1024
FIELDS={"symbol","venue","quote","interval_min","format","source","scope","cost_eur",
        "sha256","reviewed","permission_ref"}
def valid_review(m,s,interval):
    if not isinstance(m,dict) or set(m)!=FIELDS or m["symbol"]!=s or m["quote"]!="EUR" or type(m["interval_min"]) is not int or m["interval_min"]!=interval or interval not in INTERVALS or m["format"] not in ("canonical","kraken_ohlcvt") or m["scope"]!="private_offline_research" or m["reviewed"] is not True or type(m["cost_eur"]) is not int or m["cost_eur"]!=0:
        raise ValueError("Exact reviewed research record required")
    for key in ("source","venue","permission_ref","sha256"):
        if not isinstance(m[key],str) or not m[key].strip() or len(m[key])>500:
            raise ValueError("Review metadata")
    if len(m["sha256"])!=64 or any(c not in "0123456789abcdef" for c in m["sha256"]):
        raise ValueError("File hash")
    if m["format"]=="kraken_ohlcvt" and m["venue"]!="kraken":
        raise ValueError("Kraken venue required")
def load(path, meta, symbol, interval):
    valid_review(meta,symbol,interval)
    p=Path(path)
    if p.is_symlink() or not p.is_file() or p.stat().st_size>MAX_BYTES:
        raise ValueError("File budget")
    raw=p.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=meta["sha256"]: raise ValueError("File hash mismatch")
    reader=csv.reader(io.StringIO(raw.decode("utf-8")))
    native=meta["format"]=="kraken_ohlcvt"
    if not native and next(reader,None)!=["timestamp","open","high","low","close","volume"]:
        raise ValueError("Canonical CSV header")
    rows=[]; step=interval*60; now=int(time.time())
    for line in reader:
        if len(line)!=(7 if native else 6) or len(rows)>=MAX_ROWS:
            raise ValueError("Row shape or budget")
        ts=int(line[0]); o,h,l,c,v=map(float,line[1:6])
        if str(ts)!=line[0] or ts<0 or ts%step or ts+step>now or (rows and ts!=rows[-1][0]+step):
            raise ValueError("Incomplete, future, misaligned or missing interval")
        if not all(math.isfinite(x) and abs(x)<=1e15 for x in (o,h,l,c,v)) or not 1e-12<=l<=min(o,c)<=max(o,c)<=h or v<=0:
            raise ValueError("Invalid OHLCV or zero-volume bar")
        if native and (not line[6].isdigit() or int(line[6])<1):
            raise ValueError("Invalid trade count")
        rows.append((ts,o,h,l,c,v))
    if not rows: raise ValueError("Empty file")
    return rows
