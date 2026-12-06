"""Private content-addressed OHLCV archive. Operator must confirm data rights."""
import csv,hashlib,io,json,re,time
from pathlib import Path
from .history import load_csv
from .advanced import validate,Bar

def archive(csv_path,root,source,license_ref,interval,quote,asset):
    if not all(isinstance(s,str) and s.strip() and len(s)<=500 for s in (source,license_ref,quote,asset)):
        raise ValueError("Source, license, quote and asset required")
    bars,meta=load_csv(csv_path,source,interval)
    raw=Path(csv_path).read_bytes()
    digest=hashlib.sha256(raw).hexdigest()
    if digest!=meta["sha256"]: raise ValueError("Source changed during import")
    manifest={**meta,"license_ref":license_ref,"quote":quote,"asset":asset,"format":"ohlcv","id":digest}
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    data=root/(digest+".csv"); info=root/(digest+".json")
    if info.exists():
        if json.loads(info.read_text())!=manifest or not data.exists() or hashlib.sha256(data.read_bytes()).hexdigest()!=digest:
            raise ValueError("Archive conflict")
    else:
        if data.exists(): raise ValueError("Incomplete prior import")
        with data.open("xb") as f: f.write(raw)
        with info.open("x") as f: json.dump(manifest,f,indent=2,allow_nan=False)
    return manifest

def load_archive(root,digest):
    if not re.fullmatch(r"[a-f0-9]{64}",digest): raise ValueError("Invalid archive ID")
    root=Path(root);meta=json.loads((root/(digest+".json")).read_text())
    bars,actual=load_csv(root/(digest+".csv"),meta["source"],meta["interval_ms"])
    if actual["sha256"]!=digest or any(meta.get(k)!=v for k,v in actual.items()):
        raise ValueError("Archive integrity failure")
    return bars,meta

def load_maketo(path,start="2022-01-01",end="2025-01-01",expected_blob=None):
    """OHLC composite; no invented volume; only close-based V2 research."""
    from datetime import date,datetime,timezone
    from math import isfinite
    from paper_engine import Candle
    raw=Path(path).read_bytes()
    if len(raw)>20_000_000: raise ValueError("File too large")
    blob=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()
    if expected_blob and blob!=expected_blob: raise ValueError("Source version mismatch")
    first,last=date.fromisoformat(start),date.fromisoformat(end)
    if first>=last: raise ValueError("Invalid range")
    candles=[]
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        day=date.fromisoformat(row["date"])
        if not first<=day<last: continue
        o,h,l,c=(float(row[k]) for k in ("open_usd","high_usd","low_usd","close_usd"))
        if not all(isfinite(x) for x in (o,h,l,c)) or not 0<l<=min(o,c)<=max(o,c)<=h:
            raise ValueError("Invalid OHLC")
        ts=int(datetime(day.year,day.month,day.day,tzinfo=timezone.utc).timestamp()*1000)
        candles.append(Candle(ts,o,c))
    if len(candles)!=(last-first).days or any(b.ts-a.ts!=86400000 for a,b in zip(candles,candles[1:])):
        raise ValueError("Incomplete daily history")
    if not candles or candles[0].ts!=int(datetime(first.year,first.month,first.day,tzinfo=timezone.utc).timestamp()*1000):
        raise ValueError("Wrong range")
    if candles[-1].ts+86400000>int(time.time()*1000): raise ValueError("Unclosed candle")
    return candles,{"source":"Maketo, Bitcoin Historical Returns by Month and Year, https://maketo.com/bitcoin/historical-returns","license":"CC BY 4.0","git_blob":blob,"sha256":hashlib.sha256(raw).hexdigest(),"format":"OHLC composite, no volume","quote":"USD","start":start,"end_exclusive":end,"count":len(candles)}
