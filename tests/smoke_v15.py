"""Disposable Docker test: isolated runner, actual process death, stale heartbeat, restart."""
import os,base64,json,time,subprocess
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
BASE="http://127.0.0.1:8000/api/realtime-v15/status"
AUTH="Basic "+base64.b64encode(("research:"+os.environ["TERMINAL_PASSWORD"]).encode()).decode()
COMPOSE=["docker","compose","-f","compose.yaml","-f","compose.v15.yaml","--profile","paper-v15"]
def get(auth=True):
    req=Request(BASE,headers={"Authorization":AUTH} if auth else {})
    with urlopen(req,timeout=10) as f:return json.load(f)
def wait(predicate,seconds=180):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        try:
            r=get()
            if predicate(r):return r
        except (OSError,URLError,HTTPError):pass
        time.sleep(1)
    raise AssertionError("Expected V15 state not observed")
try:get(False)
except HTTPError as e:assert e.code==401
else:raise AssertionError("V15 endpoint unauthenticated")
container=subprocess.check_output(COMPOSE+["ps","-q","paper-v15"],text=True).strip()
info=json.loads(subprocess.check_output(["docker","inspect",container],text=True))[0]
assert info["HostConfig"]["NetworkMode"]=="none"
assert info["Config"]["User"]=="paper"
assert info["HostConfig"]["ReadonlyRootfs"]
assert not any("PASSWORD=" in e or "API_KEY=" in e or "DATABASE_URL=" in e for e in info["Config"]["Env"])
active=wait(lambda r:r["heartbeat"]=="fresh" and r["report"]["context"]["warmup_ready"] and r["report"]["status"]=="running")
before=active["report"];assert before["live_orders"] is False
subprocess.run(COMPOSE+["kill","-s","SIGKILL","paper-v15"],check=True,timeout=30)
subprocess.run(COMPOSE+["stop","paper-v15"],check=True,timeout=30)
stale=wait(lambda r:r["heartbeat"]=="stale",30)
checkpoint=stale["report"]
assert checkpoint["session"]==before["session"] and checkpoint["cursor"]>=before["cursor"]
subprocess.run(COMPOSE+["up","-d","--no-deps","paper-v15"],check=True,timeout=90)
after=wait(lambda r:r["heartbeat"]=="fresh" and r["report"]["cursor"]>=checkpoint["cursor"] and r["report"]["session"]==checkpoint["session"])
assert after["report"]["manifest_sha256"]==before["manifest_sha256"]
done=wait(lambda r:r["heartbeat"]=="fresh" and r["report"]["status"]=="completed",240)["report"]
assert done["session"]==before["session"] and done["cursor"]==done["total"]==32402
assert done["context"]["closed_bars"]["14400"]==2
assert done["counts"].get("buy_fill",0)>0
assert done["live_connected"] is False and done["provider_authorized"] is False
print("V15_DOCKER_OK "+json.dumps({"before_cursor":before["cursor"],"checkpoint_cursor":checkpoint["cursor"],"after_cursor":after["report"]["cursor"],"final_cursor":done["cursor"],"final_equity":done["equity"],"network_none":True,"stale_heartbeat_detected":True,"session_preserved":True}))
