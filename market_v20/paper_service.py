"""Operator-only paced synthetic paper service. No network or broker.

Runs a finite immutable fixture, then publishes idle heartbeats without making
up new observations. State is private; only an atomic summary crosses to UI.
"""
import argparse,fcntl,json,os,signal,tempfile,time,uuid
from pathlib import Path
from .paper_stream import Stream,demo_config,fixture_events
from .__main__ import private

ENGINE="v20-paper-service-1"
HEARTBEAT=2
MAX_REPORT=256*1024

def atomic_report(root,body):
    raw=json.dumps(body,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if len(raw)>MAX_REPORT:raise ValueError("Report budget")
    fd,name=tempfile.mkstemp(prefix=".report-",dir=root)
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchmod(f.fileno(),0o644);f.write(raw);f.flush();os.fsync(f.fileno())
        os.replace(name,root/"latest.json")
        d=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(d)
        finally:os.close(d)
    finally:
        if os.path.exists(name):os.unlink(name)

def publish(root,engine,status,start,reason=None,*,instance=None):
    body={"schema":1,"service":ENGINE,"source":"synthetic_fixture",
          "status":status,"published_ns":str(time.time_ns()),"instance_id":instance or uuid.uuid4().hex,
          "process_elapsed_s":round(time.monotonic()-start,3),"market_feed_connected":False,
          "live_orders":False,"promotion_allowed":False,"real_capital_eur":0,
          "fault_reason":reason,"report":engine.report(recent_limit=40) if engine else None}
    atomic_report(root,body);return body

def serve(state,reports,pace_ms=100,once=False):
    if type(pace_ms) is not int or not 10<=pace_ms<=1000:raise ValueError("Pace")
    state=private(state);reports=private(reports)
    if state==reports or state in reports.parents or reports in state.parents:raise ValueError("Separate state and summary roots")
    if not state.is_dir() or not reports.is_dir():raise ValueError("Existing roots required")
    if state.stat().st_mode&0o077:raise ValueError("Private state directory permissions")
    lockfd=os.open(state/"service.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    start=time.monotonic();stop=False;instance=uuid.uuid4().hex
    def request_stop(*args):
        nonlocal stop
        stop=True
    old={}
    try:
        fcntl.flock(lockfd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for sig in (signal.SIGTERM,signal.SIGINT):
            old[sig]=signal.signal(sig,request_stop)
        with Stream(state/"session.db",demo_config()) as engine:
            events=list(fixture_events());report=engine.report()
            if report["observations"]>len(events):raise ValueError("Unexpected session scope")
            # Verify committed prefix really belongs to the exact fixture.
            from .paper_runtime import canonical
            for seq,raw in engine.db.execute("SELECT seq,input FROM observations ORDER BY seq"):
                if raw!=canonical(events[seq-1]):raise ValueError("Fixture prefix mismatch")
            publish(reports,engine,"fault" if report["fault"] else "running",start,instance=instance)
            if report["fault"]:return 2
            next_publish=time.monotonic()+HEARTBEAT
            for event in events[report["observations"]:]:
                if stop:break
                if engine.consume(event)=="faulted":
                    publish(reports,engine,"fault",start,"engine_fault",instance=instance);return 2
                if time.monotonic()>=next_publish:
                    publish(reports,engine,"running",start,instance=instance);next_publish=time.monotonic()+HEARTBEAT
                time.sleep(pace_ms/1000)
            if stop:
                publish(reports,engine,"stopped",start,instance=instance);return 0
            publish(reports,engine,"completed",start,instance=instance)
            if once:return 0
            # Idle is explicitly NOT a running market or ongoing trading.
            while not stop:
                time.sleep(HEARTBEAT)
                if not stop:publish(reports,engine,"completed",start,instance=instance)
            publish(reports,engine,"stopped",start,instance=instance);return 0
    finally:
        for sig,handler in old.items():signal.signal(sig,handler)
        os.close(lockfd)

def main():
    p=argparse.ArgumentParser(description="Isolated synthetic V20 service")
    p.add_argument("--state",required=True);p.add_argument("--reports",required=True)
    p.add_argument("--pace-ms",type=int,default=100);p.add_argument("--once",action="store_true")
    p.add_argument("--confirm-synthetic",action="store_true")
    a=p.parse_args()
    if not a.confirm_synthetic:p.error("Explicit synthetic-only confirmation required")
    raise SystemExit(serve(a.state,a.reports,a.pace_ms,a.once))
if __name__=="__main__":main()
