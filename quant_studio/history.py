"""Authorized data only. Local CSV with provenance; optional public CCXT."""
import csv, hashlib, time
from pathlib import Path
from .advanced import Bar,validate

def load_csv(path,source,interval=3600000):
    if not source.strip(): raise ValueError("Source required")
    p=Path(path); raw=p.read_bytes()
    if len(raw)>20_000_000: raise ValueError("Dataset too large")
    import io
    rows=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    bars=[Bar(int(r["ts"]),*(float(r[k]) for k in ("open","high","low","close","volume"))) for r in rows]
    validate(bars,interval)
    if bars[-1].ts+interval>int(time.time()*1000): raise ValueError("Unclosed candle")
    return bars,{"source":source,"sha256":hashlib.sha256(raw).hexdigest(),"interval_ms":interval,"count":len(bars),"first":bars[0].ts,"last":bars[-1].ts}

def public_bars(exchange="kraken",symbol="BTC/EUR",timeframe="1h",limit=300):
    from .data_rights import market_permission
    permission_ref=market_permission(exchange)
    import ccxt
    if exchange not in {"kraken","coinbase"} or symbol not in {"BTC/EUR","ETH/EUR"} or timeframe not in {"1h","1d"} or not 30<=limit<=300:
        raise ValueError("Unsupported request")
    client=getattr(ccxt,exchange)({"enableRateLimit":True,"timeout":10000})
    interval=client.parse_timeframe(timeframe)*1000; now=int(time.time()*1000)
    rows=client.fetch_ohlcv(symbol,timeframe,since=now-(limit+2)*interval,limit=limit+2)
    bars=[Bar(int(t),o,h,l,c,v) for t,o,h,l,c,v in rows if t+interval<=now][-limit:]
    validate(bars,interval)
    if len(bars)<30 or now-(bars[-1].ts+interval)>2*interval: raise ValueError("Insufficient or stale data")
    return bars,{"source":exchange+":"+symbol+":"+timeframe,"interval_ms":interval,"count":len(bars),"first":bars[0].ts,"last":bars[-1].ts,"retrieved_at_ms":now,"permission_ref":permission_ref}
