"""CI-only: actual PostgreSQL arbitration, request races and restart."""
import os,base64,json,subprocess,uuid,time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from decimal import Decimal as D
BASE="http://127.0.0.1:8000/api/bots-v12"
AUTH="Basic "+base64.b64encode(("research:"+os.environ["TERMINAL_PASSWORD"]).encode()).decode()
def call(path,body=None,auth=True):
    headers={"Authorization":AUTH} if auth else {}
    if body is not None:headers["Content-Type"]="application/json"
    req=Request(BASE+path,headers=headers,data=None if body is None else json.dumps(body).encode())
    with urlopen(req,timeout=30) as r:return json.load(r)
def fails(code,path,body=None,auth=True):
    try:call(path,body,auth)
    except HTTPError as e:assert e.code==code,(e.code,e.read())
    else:raise AssertionError("Expected HTTP "+str(code))
fails(401,"/status",auth=False)
status=call("/status")
assert status["live_orders"] is False and status["autonomous_runner"] is False
ident=str(uuid.uuid4());path="/sessions/"+ident
created=call("/sessions",{"id":ident});assert created==call("/sessions",{"id":ident})
rev=0
def body(action,**kw):return {"request_id":str(uuid.uuid4()),"expected_revision":rev,"action":action,**kw}
def cmd(action,**kw):
    global rev
    r=call(path+"/command",body(action,**kw));rev=r["revision"];return r
for bid,priority,symbol in (("a",90,"BTC/USD"),("b",10,"BTC/USD"),("c",50,"ETH/USD")):
    cmd("create_bot",config={"id":bid,"name":bid,"strategy":"scalp_v9","symbol":symbol,"allocation_bps":1000,"priority":priority})
    cmd("activate",bot_id=bid)
cmd("start")
# Two commands with different idempotency keys but same expected revision: one winner.
reqs=[body("advance",count=2),body("advance",count=2)]
def attempt(r):
    try:return 200,call(path+"/command",r)
    except HTTPError as e:return e.code,None
with ThreadPoolExecutor(max_workers=2) as pool:out=list(pool.map(attempt,reqs))
assert sorted(x[0] for x in out)==[200,409],out
winner=next(i for i,x in enumerate(out) if x[0]==200)
r=out[winner][1];rev=r["revision"]
assert D(r["state"]["reserved"])==2000 and r["state"]["tick"]==2
dupe=call(path+"/command",reqs[winner]);assert dupe["duplicate"] and dupe["state"]==r["state"]
fails(409,path+"/command",reqs[winner]|{"count":3})
fails(422,path+"/command",body("advance",count=1)|{"bid":"1"})
before=call(path)
subprocess.run(["docker","compose","restart","terminal"],check=True,timeout=60)
for _ in range(45):
    try:
        after=call(path);break
    except (OSError,URLError,HTTPError):time.sleep(2)
else:raise RuntimeError("Terminal did not restart")
assert before==after
r=cmd("pause",bot_id="a");assert D(r["state"]["reserved"])==1000
r=cmd("advance",count=1);assert r["state"]["bots"]["a"]["entries"]==0 and r["state"]["bots"]["c"]["entries"]==1
r=cmd("global_stop");assert r["state"]["global_halt"]
r=cmd("advance",count=3);assert r["state"]["bots"]["c"]["closed"]==1
fails(409,path+"/command",body("activate",bot_id="a"))
# Restricted role cannot modify or delete event ledger.
code="""from terminal_api import connect
with connect() as db:
 assert db.execute("SELECT has_table_privilege(current_user,'bot_events','INSERT')").fetchone()[0]
 assert not db.execute("SELECT has_table_privilege(current_user,'bot_events','UPDATE') OR has_table_privilege(current_user,'bot_events','DELETE')").fetchone()[0]
"""
subprocess.run(["docker","compose","exec","-T","terminal","python","-c",code],check=True)
print("V12_DB_OK shared wallet, concurrent revision race, idempotency, exact restart, pause, global stop and journal grants")
