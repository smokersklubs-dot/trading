"""Bounded acquisition-only extension. External capture requires explicit rights.
Does not connect to V15 paper wallet; synthetic pilot remains isolated.
"""
import os,time,json,fcntl
from decimal import Decimal
from market_v8.events import Envelope,normalize,NS,SYMBOLS
from market_v8.book import Book
from market_v8.collector import URL,subscribe,require_permission
from .archive import Archive

MAX_SECONDS=12*3600
MAX_EVENTS=45000
MAX_BYTES=60*1024**2
FLUSH_SECONDS=60
def clock_guard(wall,mono,old_wall,old_mono):
    if wall<old_wall or mono<old_mono or abs((wall-old_wall)-(mono-old_mono))>250_000_000:
        raise ValueError("Wall/monotonic clock discontinuity")

def capture(root,symbol,seconds):
    require_permission()
    if os.getenv("SKLUBS_V15_CAPTURE_PERMISSION","").strip()=="":
        raise ValueError("Separate reviewed long-capture rights required")
    # Explicit reviewed host clock assertion, not NTP measurement.
    if os.getenv("SKLUBS_V15_CLOCK_REVIEWED")!="1":raise ValueError("Review host time synchronization first")
    if symbol not in SYMBOLS or type(seconds) is not int or not 30<=seconds<=MAX_SECONDS:raise ValueError("Capture bounds")
    from market_v8.store import safe_root
    from websockets.sync.client import connect
    from websockets.exceptions import ConnectionClosed,WebSocketException
    path=safe_root(root);fd=os.open(path/".writer.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        a=Archive(path);reports=[]
        try:
            a.interrupt_open()
            for (sid,) in a.db.execute("SELECT id FROM sessions WHERE state!='open' AND manifest_hash IS NULL ORDER BY id").fetchall():reports.append(a.export(sid))
            deadline=time.monotonic()+seconds
            attempts=0
            while time.monotonic()<deadline and attempts<32:
                attempts+=1;env=Envelope("kraken",symbol);book=Book();last_id=None;size=0;started=False;last=time.time_ns()
                reason="disconnect"
                try:
                    with connect(URL,proxy=None,open_timeout=10,close_timeout=2,max_size=1_000_000,max_queue=16,ping_interval=20,ping_timeout=10) as ws:
                        wall,mono=time.time_ns(),time.monotonic_ns();last=wall;last_flush=time.monotonic()
                        try:a.append([env.make("start",wall,{"reason":"connected"})])
                        except Exception as exc:raise RuntimeError("WAL initialization failed") from exc
                        started=True;subscribe(ws,symbol)
                        while time.monotonic()<deadline and env.seq<MAX_EVENTS:
                            raw=ws.recv(timeout=min(10,max(.01,deadline-time.monotonic())))
                            now,m=time.time_ns(),time.monotonic_ns();clock_guard(now,m,wall,mono);wall,mono=now,m
                            msg=json.loads(raw,parse_float=Decimal,parse_constant=lambda x:(_ for _ in ()).throw(ValueError("Nonfinite JSON")))
                            checkpoint=env.seq;rows=normalize(msg,env,now)
                            try:
                                for e in rows:
                                    if e["event_ns"] is not None and not 0<=now-e["event_ns"]<=2*NS:raise ValueError("Stale/skewed source")
                                    if e["kind"]=="trade":
                                        tid=e["payload"]["trade_id"]
                                        if last_id is not None and tid<=last_id:raise ValueError("Duplicate trade")
                                        last_id=tid
                                    book.apply(e)
                                from market_v8.events import canonical
                                amount=sum(len(canonical(e)) for e in rows)
                                if env.seq>=MAX_EVENTS or size+amount>=MAX_BYTES:
                                    env.seq=checkpoint;reason="stopped";break
                            except (ValueError,TypeError,KeyError):
                                env.seq=checkpoint;raise
                            if rows:
                                try:
                                    a.append(rows);size+=amount;last=now
                                    if time.monotonic()-last_flush>=FLUSH_SECONDS:
                                        a.flush(env.session,force=True);last_flush=time.monotonic()
                                    else:a.flush(env.session)
                                except Exception as exc:raise RuntimeError("Durable capture write failed") from exc
                                if a.writer(env.session).chunks>=450:
                                    reason="stopped";break
                        else:reason="completed" if time.monotonic()>=deadline else "stopped"
                except TimeoutError:reason="completed" if time.monotonic()>=deadline else "timeout"
                except (ConnectionClosed,WebSocketException,OSError):reason="disconnect"
                except (ValueError,TypeError,KeyError,AttributeError):reason="invalid_data"
                if started:
                    # If normalize failed mid-batch, anchor marker to committed WAL sequence.
                    committed=a.db.execute("SELECT count,last_recv FROM sessions WHERE id=?",(env.session,)).fetchone()
                    env.seq=committed[0]
                    a.append([env.make("end" if reason=="completed" else "gap",max(time.time_ns(),committed[1]),{"reason":reason})])
                    reports.append(a.export(env.session))
                if time.monotonic()<deadline:time.sleep(min(2**min(attempts,3),8))
            return {"captures":reports,"attempts":attempts,"duration_target_reached":time.monotonic()>=deadline,"market_connection":False,"paper_connected":False,
                    "note":"Separate captures; interruptions not stitched. No paper wallet activation."}
        finally:a.close()
