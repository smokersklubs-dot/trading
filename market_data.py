"""Public OHLCV only. No credentials. No execution."""
import time
from paper_engine import Candle

def fetch_closed(symbol="BTC/EUR", timeframe="1h", limit=200, exchange="kraken"):
    from quant_studio.data_rights import market_permission
    market_permission(exchange)
    import ccxt
    if exchange not in {"kraken","coinbase"} or timeframe not in {"1h","1d"}:
        raise ValueError("Unsupported exchange or interval")
    if symbol not in {"BTC/EUR","ETH/EUR"} or not 30<=limit<=300:
        raise ValueError("Unsupported symbol or limit")
    client=getattr(ccxt,exchange)({"enableRateLimit":True,"timeout":10000})
    duration=client.parse_timeframe(timeframe)*1000
    now=int(time.time()*1000)
    rows=client.fetch_ohlcv(symbol,timeframe,since=now-(limit+2)*duration,limit=limit+2)
    closed=[Candle(int(t),float(o),float(c)) for t,o,h,l,c,v in rows if t+duration<=now][-limit:]
    if len(closed)<30 or now-(closed[-1].ts+duration)>2*duration:
        raise ValueError("Insufficient or stale market data")
    return closed,duration
