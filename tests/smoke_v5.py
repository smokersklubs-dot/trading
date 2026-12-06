"""Integration smoke against running Docker stack. Not discovered by unit suite."""
import os,base64,json,time
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError

BASE="http://127.0.0.1:8000"
AUTH="Basic "+base64.b64encode(("research:"+os.environ["TERMINAL_PASSWORD"]).encode()).decode()
def call(path,body=None,auth=True):
    headers={"Authorization":AUTH} if auth else {}
    if body is not None: headers["Content-Type"]="application/json"
    req=Request(BASE+path,headers=headers,data=None if body is None else json.dumps(body).encode())
    with urlopen(req,timeout=120) as r: return json.load(r)
for _ in range(60):
    try:
        assert call("/health",auth=False)["status"]=="ok"
        break
    except (HTTPError,URLError,OSError): time.sleep(2)
else: raise RuntimeError("Stack unavailable")
try: call("/api/datasets",auth=False)
except HTTPError as e: assert e.code==401
else: raise AssertionError("Authentication missing")
assert len(call("/api/datasets"))>=2
assert len(call("/api/market/DEMO-A-1h")["bars"])==360
req={"dataset":"DEMO-A-1h","entry":{"mode":"all","rules":[["close",">",0]]},"exit":{"mode":"all","rules":[["close","<",0]]}}
r=call("/api/research",req)
assert r["result"]["orders"] and r["id"]
assert any(x["id"]==r["id"] for x in call("/api/journal"))
with urlopen(BASE+"/",timeout=10) as r: assert b"SKLUBS" in r.read()
print("V5 smoke passed: health, auth, data, research, journal, static build")
