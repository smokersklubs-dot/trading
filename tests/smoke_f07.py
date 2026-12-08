"""Disposable Docker CI: persisted fills, idempotency, conflicts, stop and restart."""
import os,base64,json,subprocess,uuid,time
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
BASE="http://127.0.0.1:8000"
AUTH="Basic "+base64.b64encode(("research:"+os.environ["TERMINAL_PASSWORD"]).encode()).decode()
def call(path,body=None,auth=True):
    headers={"Authorization":AUTH} if auth else {}
    if body is not None:headers["Content-Type"]="application/json"
    req=Request(BASE+path,headers=headers,data=None if body is None else json.dumps(body).encode())
    with urlopen(req,timeout=120) as r:return json.load(r)
def fails(code,path,body=None,auth=True):
    try:call(path,body,auth)
    except HTTPError as e:assert e.code==code,(e.code,e.read())
    else:raise AssertionError("Expected HTTP "+str(code))
fails(401,"/api/paper/status",auth=False)
status=call("/api/paper/status")
assert status["market_feed_connected"] is False and status["live_orders"] is False and status["activation"]=="blocked"
ident=str(uuid.uuid4());path="/api/paper/sessions/"+ident
created=call("/api/paper/sessions",{"id":ident})
assert created["revision"]==0 and created==call("/api/paper/sessions",{"id":ident})
def body(rev,action,count=None):
    d={"request_id":str(uuid.uuid4()),"expected_revision":rev,"action":action}
    if count is not None:d["count"]=count
    return d
req=body(0,"advance",40)
r=call(path+"/command",req)
assert r["revision"]==1 and r["state"]["fills"]==1
duplicate=call(path+"/command",req)
assert duplicate["duplicate"] and duplicate["state"]==r["state"]
fails(409,path+"/command",req|{"count":39})
fails(409,path+"/command",body(0,"pause"))
fails(422,path+"/command",body(1,"advance",41))
# A caller cannot supply a market price or change the source.
fails(422,path+"/command",body(1,"advance",1)|{"bid":"1"})
before=call(path)
assert len(before["fills"])==1 and len(before["events"])==40
subprocess.run(["docker","compose","restart","terminal"],check=True,timeout=60)
for _ in range(45):
    try:
        after=call(path)
        break
    except (OSError,URLError,HTTPError):time.sleep(2)
else:raise RuntimeError("Terminal did not restart")
assert before==after
paused=call(path+"/command",body(1,"pause"));assert paused["state"]["status"]=="paused"
fails(409,path+"/command",body(2,"advance",1))
resumed=call(path+"/command",body(2,"resume"));assert resumed["state"]["status"]=="running"
halt=call(path+"/command",body(3,"test_stale"))
assert halt["state"]["reason"]=="stale_quote" and halt["state"]["status"]=="halted"
assert halt["state"]["fills"]==1 and halt["state"]["qty"]==before["state"]["qty"]
fails(409,path+"/command",body(4,"resume"))
other=str(uuid.uuid4());call("/api/paper/sessions",{"id":other})
stopped=call("/api/paper/sessions/"+other+"/command",body(0,"stop"))
assert stopped["state"]["reason"]=="operator_kill_switch"
print("F07_DB_OK authenticated, synthetic-only, decimal fill, duplicate and conflict guards, exact restart persistence, pause/resume, stale and kill latch")
