"""Disposable CI private stack, actual runtime isolation, 180s soak and full volume restore."""
import base64,json,os,time,subprocess,uuid
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from pathlib import Path
C=["docker","compose","-f","compose.v16.yaml"]
BASE="http://127.0.0.1:8000"
AUTH="Basic "+base64.b64encode(("research:"+os.environ["TERMINAL_PASSWORD"]).encode()).decode()
def get(path,auth=True):
    req=Request(BASE+path,headers={"Authorization":AUTH} if auth else {})
    with urlopen(req,timeout=10) as r:return json.load(r)
def run(args,timeout=120):
    return subprocess.check_output(args,text=True,timeout=timeout)
def wait(predicate,seconds=240):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        try:
            r=get("/api/realtime-v15/status")
            if predicate(r):return r
        except (OSError,URLError,HTTPError):pass
        time.sleep(2)
    raise AssertionError("Expected V16 state not observed")
assert os.getenv("CI")=="true","Disposable CI only"
for path in ("/api/release-v16/status","/api/realtime-v15/status"):
    try:get(path,False)
    except HTTPError as e:assert e.code==401
    else:raise AssertionError("Endpoint unauthenticated")
release=get("/api/release-v16/status")
assert release["hft_runtime"]=="excluded" and not release["release_approved"] and not release["live_orders"]
for name in ("terminal","worker","paper-v15"):
    run(C+["exec","-T",name,"python","-c","import importlib.util; assert importlib.util.find_spec('hftbacktest') is None; assert importlib.util.find_spec('optuna') is None"])
paper=run(C+["ps","-q","paper-v15"]).strip();info=json.loads(run(["docker","inspect",paper]))[0]
assert info["HostConfig"]["NetworkMode"]=="none" and info["Config"]["User"]=="paper" and info["HostConfig"]["ReadonlyRootfs"]
assert not info["HostConfig"]["Privileged"]
assert not any("PASSWORD=" in e or "API_KEY=" in e or "DATABASE_URL=" in e for e in info["Config"]["Env"])
first=wait(lambda x:x["heartbeat"]=="fresh" and x["report"]["context"]["warmup_ready"])
sid=first["report"]["session"];cursor=first["report"]["cursor"];rev=first["report"]["revision"]
begin=time.monotonic();samples=0;states=set();max_age=0
while True:
    status=get("/api/realtime-v15/status");r=status["report"];security=get("/api/security/status")
    assert status["heartbeat"]=="fresh" and r["status"] in ("running","completed"),status
    assert r["session"]==sid and r["cursor"]>=cursor and r["revision"]>=rev
    assert not r["live_orders"] and not r["live_connected"] and not r["provider_authorized"]
    assert security["database_role"]=="sklubs_app" and security["monitor"]["state"]=="healthy"
    assert security["worker"]["state"] in ("idle","busy"),security
    cursor,rev=r["cursor"],r["revision"];states.add(r["status"]);samples+=1
    max_age=max(max_age,status["age_seconds"])
    if time.monotonic()-begin>=180:break
    time.sleep(5)
duration=time.monotonic()-begin
done=wait(lambda x:x["heartbeat"]=="fresh" and x["report"]["status"]=="completed")["report"]
assert done["session"]==sid and done["cursor"]==done["total"]==32402
assert done["counts"].get("buy_fill",0)>0
run(C+["stop","paper-v15"])
stale=wait(lambda x:x["heartbeat"]=="stale",30)
assert stale["report"]["session"]==sid
volume="sklubs-v16-ci-restore-"+uuid.uuid4().hex[:12]
run(["docker","volume","create",volume])
try:
    image=info["Image"]
    run(["docker","run","--rm","--network","none","--read-only","--cap-drop","ALL","--cap-add","CHOWN","--cap-add","FOWNER","--user","0:0","-v",volume+":/backup","--entrypoint","sh",image,"-ec","chmod 0700 /backup; chown 10015:10015 /backup"])
    code="""import json
from market_v15.backup_v16 import snapshot,restore,fingerprint
a=fingerprint('/state')
m=snapshot('/state','/backup/snapshot')
b=restore('/backup/snapshot','/backup/restored')
assert a==b,(a,b)
print('V16_RESTORE '+json.dumps({'fingerprint':a,'files':len(m['files']),'bytes':sum(x['bytes'] for x in m['files'])}))
"""
    output=run(C+["run","--rm","--no-deps","-T","-v",volume+":/backup","--entrypoint","python","paper-v15","-c",code],timeout=240)
    print(output)
    line=next(x for x in output.splitlines() if x.startswith("V16_RESTORE "))
    restore=json.loads(line.split(" ",1)[1])
    assert restore["fingerprint"]["session"]==sid and restore["fingerprint"]["cursor"]==32402
finally:run(["docker","volume","rm",volume])
run(C+["up","-d","--no-deps","paper-v15"])
after=wait(lambda x:x["heartbeat"]=="fresh" and x["report"]["status"]=="completed",180)["report"]
assert {k:v for k,v in after.items() if k!="published_ns"}=={k:v for k,v in done.items() if k!="published_ns"}
report={"scope":"disposable_private_synthetic_stack","soak_wall_seconds":round(duration,2),"samples":samples,"states":sorted(states),
 "max_report_age_seconds":max_age,"hft_in_runtime":False,"paper_network":"none","source_session_preserved":True,
 "backup_restore_exact":True,"restore":restore,"final_cursor":after["cursor"],"final_equity":after["equity"],"live_orders":False,"cloud_target_verified":False}
Path("v16-staging-evidence.json").write_text(json.dumps(report,indent=2))
print("V16_STAGING_OK "+json.dumps(report))
