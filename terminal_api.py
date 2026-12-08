"""V5 research API. Private single-user prototype, no live trading routes."""
import os, json, time, logging, secrets
from pathlib import Path
from dataclasses import asdict,replace
from functools import lru_cache
from fastapi import FastAPI,HTTPException,Depends,Request
from fastapi.security import HTTPBasic,HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field
from quant_studio.advanced import fixture
from quant_studio.history import load_csv
from quant_studio.lab import flat,ranking
from quant_studio.walkforward import evaluate,walkforward
from quant_studio.agents import diagnostics,local_commentary

log=logging.getLogger("uvicorn.error")
app=FastAPI(title="SKLUBS private research",docs_url=None,redoc_url=None,openapi_url=None)
from quant_studio.security_f08 import ApiAdmission,AuthFailures
security=HTTPBasic(auto_error=False)
auth_failures=AuthFailures()
def auth(c:HTTPBasicCredentials|None=Depends(security)):
    p=os.getenv("TERMINAL_PASSWORD","")
    u=os.getenv("TERMINAL_USER","research")
    if len(p)<16: raise HTTPException(503,"Set a password of at least 16 characters")
    valid=c is not None and secrets.compare_digest(c.username.encode(),u.encode()) and secrets.compare_digest(c.password.encode(),p.encode())
    status=auth_failures.check(valid)
    if status==429:raise HTTPException(429,"Authentication temporarily limited",headers={"Retry-After":"60"})
    if status==401:raise HTTPException(401,"Unauthorized",headers={"WWW-Authenticate":"Basic"})

@app.middleware("http")
async def request_log(request:Request,call_next):
    start=time.monotonic()
    if request.method=="POST":
        # same-origin JSON only; protects browser Basic credentials against form CSRF
        if request.headers.get("content-type","").split(";")[0]!="application/json" or request.headers.get("sec-fetch-site") not in (None,"same-origin"):
            from fastapi.responses import JSONResponse
            return JSONResponse({"detail":"Unsupported request origin or content type"},status_code=403)
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Referrer-Policy"]="no-referrer"
    response.headers["Permissions-Policy"]="camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    response.headers["Cache-Control"]="no-store"
    log.info("research_http method=%s path=%s status=%s ms=%d",request.method,request.url.path,response.status_code,(time.monotonic()-start)*1000)
    return response

def connect():
    import psycopg
    return psycopg.connect(os.environ["DATABASE_URL"],connect_timeout=5,options="-c statement_timeout=15000 -c lock_timeout=5000")
def record(kind,payload):
    from psycopg.types.json import Jsonb
    with connect() as db:
        with db.cursor() as c:
            c.execute("INSERT INTO research_events(kind,payload) VALUES (%s,%s) RETURNING id",(kind,Jsonb(payload)))
            return c.fetchone()[0]
@app.get("/health")
def health():
    try:
        with connect() as db:
            db.execute("SELECT id FROM research_events LIMIT 1")
    except Exception: raise HTTPException(503,"Storage unavailable")
    return {"status":"ok","mode":"paper_research"}

@lru_cache(maxsize=1)
def datasets():
    # CSVs are operator-provided, never accept paths from HTTP.
    out={}
    for label,scale,interval in [("DEMO-A-1h",1.,3600000),("DEMO-B-1d",2.,86400000)]:
        bars=[replace(b,ts=i*interval,open=b.open*scale,high=b.high*scale,low=b.low*scale,close=b.close*scale) for i,b in enumerate(fixture(360))]
        out[label]=(bars,{"source":"synthetic fixture","interval_ms":interval,"count":len(bars)})
    root=Path(os.getenv("HISTORY_DIR","/data/history"))
    if root.is_dir():
        for path in sorted(root.glob("*.json"))[:20]:
            cfg=json.loads(path.read_text())
            filename=cfg["file"]
            if Path(filename).name!=filename: raise ValueError("Invalid history filename")
            csv_path=(root/filename).resolve()
            if csv_path.parent!=root.resolve(): raise ValueError("Invalid history path")
            bars,meta=load_csv(csv_path,cfg["source"],int(cfg["interval_ms"]))
            if path.stem in out: raise ValueError("Duplicate dataset id")
            out[path.stem]=(bars,meta)
    return out

from quant_studio import warehouse

def selected(name):
    if name.startswith("WH-"):
        try:return warehouse.get(connect,name[3:])
        except KeyError:raise HTTPException(404,"Unknown warehouse snapshot")
        except ValueError:raise HTTPException(409,"Warehouse integrity check failed")
    if name not in datasets(): raise HTTPException(404,"Unknown dataset")
    return datasets()[name]
@app.get("/api/datasets",dependencies=[Depends(auth)])
def list_data():
    return [{"id":k,**m} for k,(b,m) in datasets().items()]+[{**m,"id":"WH-"+m["id"]} for m in warehouse.catalog(connect)]
@app.get("/api/market/{name}",dependencies=[Depends(auth)])
def market(name:str):
    bars,meta=selected(name); latest=bars[-360:]
    return {"source":meta,"bars":[asdict(x) for x in latest],"fields":list(flat(latest,meta["interval_ms"]))}

class ResearchRequest(BaseModel):
    dataset:str
    entry:dict
    exit:dict
    period:int=Field(default=14,ge=2,le=50)
    walk:bool=False
    train:int=Field(default=180,ge=60,le=2000)
    test:int=Field(default=90,ge=30,le=1000)

@app.post("/api/research",dependencies=[Depends(auth)])
def research(q:ResearchRequest):
    bars,meta=selected(q.dataset); interval=meta["interval_ms"]
    # Explicit bounded sample (latest 5000); source and range stored.
    bars=bars[-5000:]
    try:
        result=walkforward(bars,q.entry,q.exit,q.train,q.test,interval=interval) if q.walk else evaluate(bars,q.entry,q.exit,q.period,interval)
    except (ValueError,TypeError,KeyError,OverflowError) as e:
        raise HTTPException(400,str(e)[:200])
    payload={"request":q.model_dump(),"source":meta,"sample_first":bars[0].ts,"sample_last":bars[-1].ts,"result":result}
    return {"id":record("backtest",payload),**payload}

@app.get("/api/journal",dependencies=[Depends(auth)])
def journal():
    with connect() as db:
        rows=db.execute("SELECT id,kind,created_at,payload->'request' FROM research_events ORDER BY id DESC LIMIT 50").fetchall()
    return [{"id":i,"kind":k,"created_at":t.isoformat(),"request":q} for i,k,t,q in rows]

@app.get("/api/ranking/{name}",dependencies=[Depends(auth)])
def rank(name:str):
    bars,meta=selected(name)
    return {"source":meta,"scope":"latest 360 candles; descriptive only","ranking":ranking(bars[-360:],meta["interval_ms"])}

from quant_studio.http_guard import BodyLimit
app.add_middleware(BodyLimit,limit=32768)
app.add_middleware(ApiAdmission)
from starlette.middleware.trustedhost import TrustedHostMiddleware
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost","terminal"])

from quant_studio.os_api import install
install(app,auth,connect,selected,datasets)
from quant_studio.warehouse_api import install_warehouse
install_warehouse(app,auth,connect)
from quant_studio.ai_api import install_ai_audit
install_ai_audit(app,auth,selected)
from quant_studio.paper_api import install_paper
install_paper(app,auth,connect)
from quant_studio.security_api import install_security
install_security(app,auth,connect)
from quant_studio.market_v8_api import install_market_v8
install_market_v8(app,auth)
from quant_studio.opportunity_v9_api import install_opportunity_v9
install_opportunity_v9(app,auth)
from quant_studio.scalping_v10_api import install_scalping_v10
install_scalping_v10(app,auth)
from quant_studio.day_v11_api import install_day_v11
install_day_v11(app,auth)
from quant_studio.multi_bot_api import install_multi_bot
install_multi_bot(app,auth,connect)
from quant_studio.execution_v13_api import install_execution_v13
install_execution_v13(app,auth)
from quant_studio.research_v14_api import install_research_v14
install_research_v14(app,auth)
from quant_studio.realtime_v15_api import install_realtime_v15
install_realtime_v15(app,auth)
from quant_studio.release_v16 import install_release
install_release(app,auth)
from quant_studio.tournament_v20_api import install_tournament_v20
install_tournament_v20(app,auth)
from quant_studio.reports_api import install_reports
install_reports(app,auth)
from quant_studio.trader_api import install_trader
install_trader(app,auth)
from quant_studio.paper_v20_api import install_paper_v20
install_paper_v20(app,auth)

# AI is a local CLI workflow, not an unrestricted public API.
dist=Path(__file__).parent/"terminal"/"dist"
if dist.is_dir(): app.mount("/",StaticFiles(directory=dist,html=True),name="terminal")
