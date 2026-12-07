"""Separately authorized acquisition only. A single physical connection per epoch."""
import json,os,time
from decimal import Decimal
from market_v8.events import Envelope,normalize,SYMBOLS,NS
from market_v8.book import Book
from market_v8.collector import URL,subscribe,require_permission
from market_v15.collector import clock_guard,ClockError
from .segments import Epoch,MAX_EVENTS

def run_capture(root,symbol,seconds,open_ws,source,quota_gib=8):
    from websockets.exceptions import ConnectionClosed,WebSocketException
    if symbol not in SYMBOLS or source not in ("synthetic_fixture","kraken") or type(seconds) is not int or not 1<=seconds<=12*3600:raise ValueError("Capture bounds")
    with Epoch(root,quota_gib) as a:
        if a.meta() is not None:raise ValueError("Existing epoch: recover separately and choose a new directory")
        env=Envelope(source,symbol);book=Book();trade_id=None;reason="disconnect";delays=[]
        deadline=time.monotonic()+seconds
        try:
            with open_ws() as ws:
                wall,mono=time.time_ns(),time.monotonic_ns();last_flush=time.monotonic()
                # Storage failures must stop, not look like provider disconnects.
                try:a.append([env.make("start",wall,{"reason":"connected"})])
                except Exception as e:raise RuntimeError("Start commit failed") from e
                subscribe(ws,symbol)
                while time.monotonic()<deadline:
                    raw=ws.recv(timeout=min(10,max(.01,deadline-time.monotonic())))
                    now,m=time.time_ns(),time.monotonic_ns();clock_guard(now,m,wall,mono);wall,mono=now,m
                    if not isinstance(raw,(str,bytes)) or len(raw)>1_000_000:raise ValueError("Frame budget")
                    msg=json.loads(raw,parse_float=Decimal,parse_constant=lambda x:(_ for _ in ()).throw(ValueError("Nonfinite JSON")))
                    rows=normalize(msg,env,now)
                    if env.seq>=MAX_EVENTS:
                        reason="stopped";break
                    for e in rows:
                        if e["event_ns"] is not None:
                            delta=now-e["event_ns"]
                            if not 0<=delta<=2*NS:raise ClockError("Observed clock skew")
                            delays.append(delta/1e6)
                            if len(delays)>2048:del delays[:1024]
                        if e["kind"]=="trade":
                            if trade_id is not None and e["payload"]["trade_id"]<=trade_id:raise ValueError("Nonmonotone trade ID")
                            trade_id=e["payload"]["trade_id"]
                        book.apply(e)
                    try:
                        if rows:a.append(rows)
                        if time.monotonic()-last_flush>=60:
                            a.flush(force=True);last_flush=time.monotonic()
                        elif rows:a.flush()
                    except Exception as e:raise RuntimeError("Durable capture write failed; recover committed prefix") from e
                else:reason="completed"
        except TimeoutError:reason="completed" if time.monotonic()>=deadline else "timeout"
        except ClockError:reason="clock_skew"
        except (ConnectionClosed,WebSocketException,OSError):reason="disconnect"
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):reason="invalid_data"
        m=a.meta()
        if m is None:return {"epoch":None,"reason":reason,"paper_connected":False}
        if reason=="completed" and not book.valid:reason="invalid_data"
        env.seq=m["accepted"]
        a.append([env.make("end" if reason=="completed" else "gap",max(time.time_ns(),m["last_recv"]),{"reason":reason})])
        a.flush(force=True);meta=a.meta()
        return {"epoch":meta,"reason":reason,"paper_connected":False,"live_orders":False,
            "observed_delay_p95_ms":sorted(delays)[(len(delays)*95+99)//100-1] if delays else None,
            "note":"One connection; file rotation does not reconnect. Local sequence and CRC do not establish exchange completeness."}

def capture(root,symbol,seconds,quota_gib):
    require_permission()
    if not os.getenv("SKLUBS_V16_CAPTURE_PERMISSION","").strip() or os.getenv("SKLUBS_V15_CLOCK_REVIEWED")!="1":
        raise ValueError("Reviewed storage rights and host clock evidence required")
    if type(seconds) is not int or not 30<=seconds<=12*3600:raise ValueError("30s–12h bounded capture")
    from websockets.sync.client import connect
    def open_ws():return connect(URL,proxy=None,open_timeout=10,close_timeout=2,max_size=1_000_000,max_queue=16,ping_interval=20,ping_timeout=10)
    return run_capture(root,symbol,seconds,open_ws,"kraken",quota_gib)
