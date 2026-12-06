"""Integration checks against V7 Docker stack; only synthetic fixtures."""
import os,base64,json,uuid,subprocess
from urllib.request import Request,urlopen
from urllib.error import HTTPError
BASE="http://127.0.0.1:8000"
AUTH="Basic "+base64.b64encode(("research:"+os.environ["TERMINAL_PASSWORD"]).encode()).decode()
def call(path,body=None,auth=True):
    headers={"Authorization":AUTH} if auth else {}
    if body is not None:headers["Content-Type"]="application/json"
    req=Request(BASE+path,headers=headers,data=None if body is None else json.dumps(body).encode())
    with urlopen(req,timeout=120) as r:return json.load(r)
try:call("/api/os/status",auth=False)
except HTTPError as e:assert e.code==401
else:raise AssertionError("V7 auth missing")
assert call("/api/os/status")["live_orders"] is False
with urlopen(BASE+"/",timeout=10) as response:
    assert response.headers["X-Frame-Options"]=="DENY"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
try:call("/api/os/jobs",{"oversized":"x"*33000})
except HTTPError as e:assert e.code==413
else:raise AssertionError("Oversize request not blocked")
entry={"mode":"all","rules":[["close",">",0]]}
exit={"mode":"all","rules":[["close","<",0]]}
payload={"dataset":"DEMO-A-1h","entry":entry,"exit":exit}
saved=call("/api/os/library",{"name":"CI fixture",**payload})
assert any(s["id"]==saved["id"] for s in call("/api/os/library")["saved"])
job={"id":str(uuid.uuid4()),**payload,"train":90,"test":45}
assert call("/api/os/jobs",job)["status"]=="queued"
assert call("/api/os/jobs",job)["status"]=="queued"
other={"id":str(uuid.uuid4()),**payload}
call("/api/os/jobs",other)
assert call("/api/os/jobs/"+other["id"]+"/cancel",{})["status"]=="cancelled"
subprocess.run(["docker","compose","run","--rm","--build","worker","python","-m","quant_studio.os_worker","--once"],check=True,timeout=180)
detail=call("/api/os/jobs/"+job["id"])
assert detail["status"]=="done",detail
assert detail["payload"]["train"]==90 and detail["payload"]["test"]==45
assert len(detail["result"]["result"]["folds"])==6
assert len(call("/api/os/paper-replay/DEMO-A-1h")["frames"])==120
assert len(call("/api/os/replay/DEMO-A-1h?limit=5")["frames"])==5
assert call("/api/os/portfolio-demo")["portfolio"]["fees"]>0
subprocess.run(["docker","compose","restart","terminal"],check=True,timeout=60)
# Docker restart can return before Uvicorn is accepting requests.
import time
for _ in range(45):
    try:
        assert call("/api/os/jobs/"+job["id"])["status"]=="done"
        break
    except (OSError,HTTPError):time.sleep(2)
else:raise RuntimeError("Persisted queue result unavailable after restart")
print("V7 smoke passed: private library, idempotency, cancellation, worker, persisted result, portfolio and replay")
