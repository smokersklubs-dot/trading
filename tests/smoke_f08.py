"""Disposable CI only: verify runtime role restrictions and monitor detects outage."""
import os,base64,json,time,subprocess
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
BASE="http://127.0.0.1:8000"
AUTH="Basic "+base64.b64encode(("research:"+os.environ["TERMINAL_PASSWORD"]).encode()).decode()
def call(path,headers=None):
    with urlopen(Request(BASE+path,headers={"Authorization":AUTH,**(headers or {})}),timeout=10) as r:return json.load(r)
def docker(*args):return subprocess.check_output(["docker","compose",*args],text=True,timeout=120).strip()
def db_state():return docker("exec","-T","db","psql","-X","-A","-t","-U","trading","-d","trading","-c","SELECT state FROM monitor_status WHERE id=1")
def wait_state(wanted):
    for _ in range(45):
        if db_state()==wanted:return
        time.sleep(2)
    raise RuntimeError("Monitor failed to observe "+wanted)
s=call("/api/security/status")
assert s["database_role"]=="sklubs_app" and s["live_orders"] is False and s["market_feed"]=="blocked"
try:call("/api/security/status",{"Host":"untrusted.invalid"})
except HTTPError as e:assert e.code==400
else:raise AssertionError("Host guard missing")
# Read permissions, no destructive statements even on failed protection.
rolecheck="""from terminal_api import connect
with connect() as db:
 r=db.execute("SELECT current_user,rolsuper,rolcreatedb,rolcreaterole FROM pg_roles WHERE rolname=current_user").fetchone()
 assert r[0]=='sklubs_app' and not any(r[1:]),r
 assert not db.execute("SELECT has_schema_privilege(current_user,'public','CREATE')").fetchone()[0]
 assert db.execute("SELECT has_table_privilege(current_user,'paper_events','INSERT')").fetchone()[0]
 assert not db.execute("SELECT has_table_privilege(current_user,'paper_events','UPDATE') OR has_table_privilege(current_user,'paper_events','DELETE')").fetchone()[0]
 assert not db.execute("SELECT has_table_privilege(current_user,'monitor_status','UPDATE')").fetchone()[0]
print('F08_APP_ROLE_OK')
"""
print(docker("exec","-T","terminal","python","-c",rolecheck))
workercheck="""from terminal_api import connect
with connect() as db:
 assert db.execute("SELECT current_user").fetchone()[0]=='sklubs_worker'
 assert db.execute("SELECT has_table_privilege(current_user,'experiment_jobs','UPDATE')").fetchone()[0]
 assert not db.execute("SELECT has_table_privilege(current_user,'paper_sessions','SELECT') OR has_table_privilege(current_user,'research_events','SELECT')").fetchone()[0]
 assert not db.execute("SELECT has_schema_privilege(current_user,'public','CREATE')").fetchone()[0]
print('F08_WORKER_ROLE_OK')
"""
print(docker("run","--rm","--no-deps","worker","python","-c",workercheck))
wait_state("healthy")
try:
    docker("stop","terminal")
    wait_state("unavailable")
    print("F08_MONITOR_OUTAGE_OK")
finally:
    docker("start","terminal")
wait_state("healthy")
assert call("/api/security/status")["monitor"]["state"]=="healthy"
print("F08_MONITOR_RECOVERY_OK")
# End-of-run test: repeated bad credentials block the next attempt.
blocked=False
for _ in range(10):
    try:call("/api/security/status",{"Authorization":"Basic "+base64.b64encode(b"research:bad").decode()})
    except HTTPError as e:
        if e.code==429:blocked=True;break
        assert e.code==401
    else:raise AssertionError("Incorrect credential accepted")
assert blocked
try:call("/api/security/status")
except HTTPError as e:assert e.code==429
else:raise AssertionError("Auth limit not applied")
print("F08_SECURITY_OK local auth limit, host guard, restricted roles, monitor outage and recovery")
