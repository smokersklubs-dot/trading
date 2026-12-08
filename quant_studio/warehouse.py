"""F05 immutable, content-verified OHLCV snapshots in PostgreSQL.
Only operator-authorized files; no automatic exchange access.
"""
import csv,hashlib,io,json,re,time
from pathlib import Path
from .advanced import Bar,validate

INTERVALS={60000,300000,900000,3600000,14400000,86400000}
MAX_ROWS=250000
MAX_BYTES=40_000_000

def read_csv(raw,interval,now_ms=None):
    if len(raw)>MAX_BYTES:raise ValueError("CSV size limit")
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if reader.fieldnames!=["ts","open","high","low","close","volume"]:
        raise ValueError("Expected ts,open,high,low,close,volume")
    bars=[]
    for row in reader:
        if len(bars)>=MAX_ROWS or None in row or any(v is None or not v.strip() for v in row.values()):
            raise ValueError("Row limit or missing OHLCV")
        bars.append(Bar(int(row["ts"]),*(float(row[k]) for k in ("open","high","low","close","volume"))))
    check(bars,interval,now_ms)
    return bars

def check(bars,interval,now_ms=None):
    if interval not in INTERVALS or len(bars)>MAX_ROWS:raise ValueError("Unsupported interval or size")
    validate(bars,interval)
    now=int(time.time()*1000) if now_ms is None else now_ms
    if bars[0].ts%interval or bars[-1].ts+interval>now:raise ValueError("Unaligned or unclosed candle")

def canonical(bars):
    out=io.StringIO(newline="")
    writer=csv.writer(out,lineterminator="\n")
    writer.writerow(["ts","open","high","low","close","volume"])
    for b in bars:writer.writerow([b.ts,b.open,b.high,b.low,b.close,b.volume])
    return out.getvalue().encode()

def identity(raw,meta):
    return hashlib.sha256(raw+b"\n"+json.dumps(meta,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def snapshot(bars,*,asset,quote,venue,interval,source,license_ref,permission_ref,volume_unit,parent=None,raw_sha256=None):
    check(bars,interval)
    if not all(isinstance(s,str) and s.strip() and len(s)<=500 for s in (asset,quote,venue,source,license_ref,permission_ref)):
        raise ValueError("Missing source or research-use permission")
    if not re.fullmatch(r"[A-Z0-9._-]{1,24}",asset) or not re.fullmatch(r"[A-Z0-9._-]{1,24}",quote):
        raise ValueError("Invalid asset or quote")
    if volume_unit not in {"base","quote","reported_unknown"}:raise ValueError("Declare volume unit")
    if parent is not None and not re.fullmatch(r"[a-f0-9]{64}",parent):raise ValueError("Invalid parent")
    if raw_sha256 is not None and not re.fullmatch(r"[a-f0-9]{64}",raw_sha256):raise ValueError("Invalid input hash")
    raw=canonical(bars)
    meta={"asset":asset,"quote":quote,"venue":venue,"source":source,"license_ref":license_ref,"permission_ref":permission_ref,
          "volume_unit":volume_unit,"interval_ms":interval,"count":len(bars),"first":bars[0].ts,"last":bars[-1].ts,
          "sha256":hashlib.sha256(raw).hexdigest(),"parent":parent,"raw_sha256":raw_sha256}
    return identity(raw,meta),raw,meta

def combine(old,new,interval):
    """Only matching overlaps; never overwrite a historical candle."""
    check(old,interval);check(new,interval)
    out={b.ts:b for b in old}
    for b in new:
        if b.ts in out and out[b.ts]!=b:raise ValueError("Conflicting historical candle")
        out[b.ts]=b
    result=[out[k] for k in sorted(out)]
    check(result,interval)
    return result

def resample(bars,source_interval,target_interval):
    check(bars,source_interval)
    if target_interval not in INTERVALS or target_interval<=source_interval or target_interval%source_interval:
        raise ValueError("Only integral downsampling to supported coarser intervals")
    n=target_interval//source_interval
    if bars[0].ts%target_interval or len(bars)%n:raise ValueError("Incomplete target interval")
    out=[]
    for i in range(0,len(bars),n):
        w=bars[i:i+n]
        out.append(Bar(w[0].ts,w[0].open,max(b.high for b in w),min(b.low for b in w),w[-1].close,sum(b.volume for b in w)))
    check(out,target_interval)
    return out

def migrate(connect):
    import os
    if os.getenv('SKLUBS_SCHEMA_MANAGED')=='1':return
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(7192028)")
        db.execute("""CREATE TABLE IF NOT EXISTS warehouse_snapshots(
          id TEXT PRIMARY KEY CHECK(length(id)=64), created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          metadata JSONB NOT NULL, payload BYTEA NOT NULL)""")

def put(connect,ident,raw,meta):
    from psycopg.types.json import Jsonb
    if ident!=identity(raw,meta) or hashlib.sha256(raw).hexdigest()!=meta["sha256"]:raise ValueError("Invalid snapshot")
    bars=read_csv(raw,meta["interval_ms"])
    if (len(bars),bars[0].ts,bars[-1].ts)!=(meta["count"],meta["first"],meta["last"]):raise ValueError("Snapshot metadata mismatch")
    migrate(connect)
    with connect() as db:
        db.execute("INSERT INTO warehouse_snapshots(id,metadata,payload) VALUES (%s,%s,%s) ON CONFLICT(id) DO NOTHING",(ident,Jsonb(meta),raw))
        row=db.execute("SELECT metadata,payload FROM warehouse_snapshots WHERE id=%s",(ident,)).fetchone()
        if row[0]!=meta or bytes(row[1])!=raw:raise ValueError("Snapshot collision")
    return ident

def get(connect,ident):
    if not re.fullmatch(r"[a-f0-9]{64}",ident):raise ValueError("Invalid snapshot ID")
    migrate(connect)
    with connect() as db:
        row=db.execute("SELECT metadata,payload FROM warehouse_snapshots WHERE id=%s",(ident,)).fetchone()
    if row is None:raise KeyError("Unknown snapshot")
    meta,raw=row[0],bytes(row[1])
    if identity(raw,meta)!=ident or hashlib.sha256(raw).hexdigest()!=meta["sha256"]:raise ValueError("Snapshot integrity failure")
    bars=read_csv(raw,meta["interval_ms"])
    if (len(bars),bars[0].ts,bars[-1].ts)!=(meta["count"],meta["first"],meta["last"]):raise ValueError("Snapshot metadata mismatch")
    return bars,meta

def catalog(connect):
    migrate(connect)
    with connect() as db:
        rows=db.execute("SELECT id,metadata,created_at FROM warehouse_snapshots ORDER BY created_at DESC,id LIMIT 100").fetchall()
    return [{"id":i,**m,"created_at":t.isoformat()} for i,m,t in rows]

def read_file(path):
    with Path(path).open("rb") as f:raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError("CSV size limit")
    return raw
