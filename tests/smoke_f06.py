"""Authenticate and validate the read-only deterministic audit API."""
import os,base64,json
from urllib.request import Request,urlopen
from urllib.error import HTTPError
url="http://127.0.0.1:8000/api/ai/audit/DEMO-A-1h"
try:urlopen(url,timeout=10)
except HTTPError as e:assert e.code==401
else:raise AssertionError("Audit API must require auth")
auth=base64.b64encode(("research:"+os.environ["TERMINAL_PASSWORD"]).encode()).decode()
with urlopen(Request(url,headers={"Authorization":"Basic "+auth}),timeout=120) as r:data=json.load(r)
assert data["model_connected"] is False and data["audit"]["count"]==360
assert len(data["audit"]["runs"])==20 and all("profit_factor" in x and "halt_event" in x for x in data["audit"]["runs"])
print("F06_API_OK authenticated deterministic audit; no model connected")
