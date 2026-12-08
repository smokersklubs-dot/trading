"""Explicitly gated Kraken public capture. Finite, bounded, research only."""
import json,os,time
from decimal import Decimal
from .events import SYMBOLS,NS
from .pipeline import Capture,check_root_budget,summarize,publish

URL="wss://ws.kraken.com/v2"
def require_permission():
    if os.getenv("SKLUBS_V8_ENABLE_KRAKEN")!="1" or not os.getenv("SKLUBS_MARKET_DATA_PERMISSION_KRAKEN","").strip():
        raise ValueError("Kraken disabled: operator-reviewed rights and explicit enable required")

def subscribe(socket,symbol):
    socket.send(json.dumps({"method":"subscribe","params":{"channel":"book","symbol":[symbol],"depth":10,"snapshot":True}}))
    socket.send(json.dumps({"method":"subscribe","params":{"channel":"trade","symbol":[symbol],"snapshot":False}}))

def one_connection(root,symbol,connect,seconds,clock=time.time_ns,monotonic=time.monotonic,source="kraken"):
    cap=Capture(check_root_budget(root),source,symbol,clock)
    reason="disconnect"
    try:
        with connect() as ws:
            cap.start(clock());subscribe(ws,symbol)
            deadline=monotonic()+seconds
            while monotonic()<deadline:
                remaining=deadline-monotonic()
                raw=ws.recv(timeout=min(10,max(.01,remaining)))
                now=clock()
                if not isinstance(raw,(str,bytes)) or len(raw)>1_000_000:raise ValueError("Frame budget")
                msg=json.loads(raw,parse_float=Decimal,parse_constant=lambda v:(_ for _ in ()).throw(ValueError("Nonfinite JSON")))
                cap.message(msg,now)
                if monotonic()-cap.last_flush>=5:cap.flush()
            reason="completed"
    except TimeoutError:
        reason="completed" if 'deadline' in locals() and monotonic()>=deadline else "timeout"
    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):
        reason="invalid_data"
    except OSError:
        reason="disconnect"
    except Exception as e:
        # websocket exceptions are library-specific; unexpected storage failures
        # must not be hidden or followed by more collection.
        from websockets.exceptions import ConnectionClosed,WebSocketException
        if isinstance(e,(ConnectionClosed,WebSocketException)):reason="disconnect"
        else:raise
    finally:
        try:
            if cap.started:cap.finish(reason,clock())
        finally:cap.close()
    if not cap.started:
        cap.writer.path.rmdir() # no events were published
        return {"reason":reason,"session":None}
    r=summarize(cap.writer.path);publish(root,r)
    return {"reason":reason,"session":r}

def reconnect(root,symbol,open_ws,seconds,clock=time.time_ns,monotonic=time.monotonic,sleep=time.sleep,source="kraken"):
    deadline=monotonic()+seconds
    results=[]
    for attempt in range(4):
        remaining=deadline-monotonic()
        if remaining<=0:break
        r=one_connection(root,symbol,open_ws,remaining,clock,monotonic,source);results.append(r)
        if r["reason"]=="completed":break
        if attempt<3 and deadline-monotonic()>5:sleep(min(2**(attempt+1),8))
    return {"attempts":len(results),"sessions":results,"live_connected":False}

def collect(root,symbol,seconds):
    require_permission()
    if symbol not in SYMBOLS or type(seconds) is not int or not 30<=seconds<=900:raise ValueError("Bounded capture: 30–900 seconds")
    from websockets.sync.client import connect
    # Fixed endpoint, no proxies, credentials, or user-supplied URLs.
    def open_ws():return connect(URL,proxy=None,open_timeout=10,close_timeout=2,max_size=1_000_000,max_queue=16,ping_interval=20,ping_timeout=10)
    return reconnect(root,symbol,open_ws,seconds)
