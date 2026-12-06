"""Run in isolated Docker CI; no external data, no production storage."""
import os,base64,json,subprocess
from urllib.request import Request,urlopen
from urllib.error import HTTPError

BASE="http://127.0.0.1:8000"
AUTH="Basic "+base64.b64encode(("research:"+os.environ["TERMINAL_PASSWORD"]).encode()).decode()
def call(path,body=None,auth=True):
    headers={"Authorization":AUTH} if auth else {}
    if body is not None:headers["Content-Type"]="application/json"
    req=Request(BASE+path,headers=headers,data=None if body is None else json.dumps(body).encode())
    with urlopen(req,timeout=120) as r:return json.load(r)
try:call("/api/warehouse/catalog",auth=False)
except HTTPError as e:assert e.code==401
else:raise AssertionError("Missing authorization")
code="""from quant_studio.advanced import fixture
from quant_studio.warehouse import snapshot,put
from terminal_api import connect
from dataclasses import replace
import json
ids=[]
for asset,scale in [('F05A',1.),('F05B',2.)]:
 b=[replace(x,open=x.open*scale,high=x.high*scale,low=x.low*scale,close=x.close*scale) for x in fixture(180)]
 i,raw,m=snapshot(b,asset=asset,quote='USD',venue='synthetic fixture',interval=3600000,source='synthetic fixture',license_ref='test',permission_ref='test',volume_unit='base')
 put(connect,i,raw,m);put(connect,i,raw,m);ids.append(i)
print(json.dumps(ids))
"""
ids=json.loads(subprocess.check_output(["docker","compose","exec","-T","terminal","python","-c",code],text=True).strip())
catalog=call("/api/warehouse/catalog")
assert all(sum(x["id"]==i for x in catalog)==1 for i in ids)
assert all(any(d["id"]=="WH-"+i for d in call("/api/datasets")) for i in ids)
assert len(call("/api/market/WH-"+ids[0])["bars"])==180
r=call("/api/warehouse/compare",{"ids":ids})
assert len(r["datasets"])==2 and all(len(d["evaluation"])==20 for d in r["datasets"])
print("F05_DB_OK immutable snapshots, idempotent imports, authenticated catalog, market and 40 comparison runs")
