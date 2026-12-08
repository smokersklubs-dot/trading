"""Bounded acquisition only. No path from external capture to the paper wallet."""
import os,time,json,fcntl
from decimal import Decimal
from market_v8.events import Envelope,normalize,canonical,SYMBOLS,NS
from market_v8.book import Book
from market_v8.collector import URL,subscribe,require_permission
from market_v8.store import safe_root
from .archive import Archive

MAX_SECONDS=12*3600
MAX_EVENTS=45000
MAX_BYTES=60*1024**2
FLUSH_SECONDS=60
class ClockError(ValueError):pass

def clock_guard(wall,mono,old_wall,old_mono):
    if wall<old_wall or mono<old_mono or abs((wall-old_wall)-(mono-old_mono))>250_000_000:
        raise ClockError("Wall/monotonic clock discontinuity")

def run_capture(root,symbol,seconds,open_ws,source,max_attempts=32,sleep=time.sleep):
    """Internal transport seam, also exercised against an actual loopback socket."""
    from websockets.exceptions import ConnectionClosed,WebSocketException
    path=safe_root(root)
    if (path/"paper.sqlite").exists():raise ValueError("Capture root must not be a paper checkpoint root")
    fd=os.open(path/".writer.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        a=Archive(path);reports=[]
        try:
            a.interrupt_open()
            for (sid,) in a.db.execute("SELECT id FROM sessions WHERE state!='open' AND manifest_hash IS NULL ORDER BY id").fetchall():
                reports.append(a.export(sid)|{"reason":"recovered_unsealed_capture"})
            deadline=time.monotonic()+seconds
            attempts=0
            while time.monotonic()<deadline and attempts<max_attempts:
                attempts+=1;env=Envelope(source,symbol);book=Book()
                last_id=None;size=0;started=False;delays=[];reason="disconnect"
                try:
                    with open_ws() as ws:
                        wall,mono=time.time_ns(),time.monotonic_ns();last_flush=time.monotonic()
                        try:a.append([env.make("start",wall,{"reason":"connected"})])
                        except Exception as exc:raise RuntimeError("WAL initialization failed") from exc
                        started=True;subscribe(ws,symbol)
                        while time.monotonic()<deadline and env.seq<MAX_EVENTS:
                            raw=ws.recv(timeout=min(10,max(.01,deadline-time.monotonic())))
                            if not isinstance(raw,(str,bytes)) or len(raw)>1_000_000:raise ValueError("Frame budget")
                            now,m=time.time_ns(),time.monotonic_ns();clock_guard(now,m,wall,mono);wall,mono=now,m
                            msg=json.loads(raw,parse_float=Decimal,parse_constant=lambda x:(_ for _ in ()).throw(ValueError("Nonfinite JSON")))
                            rows=normalize(msg,env,now)
                            for e in rows:
                                if e["event_ns"] is not None:
                                    delta=now-e["event_ns"]
                                    if not 0<=delta<=2*NS:raise ClockError("Stale/skewed source")
                                    delays.append(delta/1e6)
                                    if len(delays)>2048:del delays[:1024]
                                if e["kind"]=="trade":
                                    tid=e["payload"]["trade_id"]
                                    if last_id is not None and tid<=last_id:raise ValueError("Duplicate trade")
                                    last_id=tid
                                book.apply(e)
                            amount=sum(len(canonical(e)) for e in rows)
                            if env.seq>=MAX_EVENTS or size+amount>=MAX_BYTES:
                                reason="stopped";break
                            # Storage errors fail the service, never get mistaken for a disconnect.
                            try:
                                if rows:a.append(rows);size+=amount
                                if time.monotonic()-last_flush>=FLUSH_SECONDS:
                                    a.flush(env.session,force=True);last_flush=time.monotonic()
                                elif rows:a.flush(env.session)
                                if a.writer(env.session).chunks>=450:
                                    reason="stopped";break
                            except Exception as exc:raise RuntimeError("Durable capture write failed") from exc
                        else:reason="completed" if time.monotonic()>=deadline else "stopped"
                except TimeoutError:reason="completed" if time.monotonic()>=deadline else "timeout"
                except (ConnectionClosed,WebSocketException,OSError):reason="disconnect"
                except ClockError:reason="clock_skew"
                except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):reason="invalid_data"
                if started:
                    if reason=="completed" and not book.valid:reason="invalid_data"
                    committed=a.db.execute("SELECT count,last_recv FROM sessions WHERE id=?",(env.session,)).fetchone()
                    env.seq=committed[0]
                    a.append([env.make("end" if reason=="completed" else "gap",max(time.time_ns(),committed[1]),{"reason":reason})])
                    r=a.export(env.session);d=sorted(delays)
                    reports.append(r|{"reason":reason,"recent_observed_delay_samples":len(d),
                       "recent_observed_delay_p95_ms":d[(len(d)*95+99)//100-1] if d else None})
                if time.monotonic()<deadline and attempts<max_attempts:sleep(min(2**min(attempts,3),8))
            return {"captures":reports,"attempts":attempts,"duration_target_reached":time.monotonic()>=deadline,
                "market_connection":False,"paper_connected":False,
                "note":"Separate captures; interruptions not stitched. Observed delay includes clock offset. No paper wallet activation."}
        finally:a.close()

def capture(root,symbol,seconds):
    require_permission()
    if not os.getenv("SKLUBS_V15_CAPTURE_PERMISSION","").strip():raise ValueError("Separate reviewed long-capture rights required")
    if os.getenv("SKLUBS_V15_CLOCK_REVIEWED")!="1":raise ValueError("Review host time synchronization first")
    if symbol not in SYMBOLS or type(seconds) is not int or not 30<=seconds<=MAX_SECONDS:raise ValueError("Capture bounds")
    from websockets.sync.client import connect
    def open_ws():return connect(URL,proxy=None,open_timeout=10,close_timeout=2,max_size=1_000_000,max_queue=16,ping_interval=20,ping_timeout=10)
    return run_capture(root,symbol,seconds,open_ws,"kraken")
