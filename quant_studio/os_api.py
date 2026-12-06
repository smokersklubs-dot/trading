"""V7 private API routes installed before static mount."""
import uuid
from dataclasses import replace
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,Field
from .os_queue import migrate,enqueue,cancel,list_jobs,job_detail,prepare
from .factory import proposals
from .advanced import fixture
from .lab import flat,regimes
from .walkforward import compile_blocks
from .portfolio import intelligence,stress,replay
from .os_portfolio import rebalance
from .paper_stream import Session,step

class Definition(BaseModel):
    name:str=Field(min_length=1,max_length=100)
    dataset:str
    entry:dict
    exit:dict

class Job(BaseModel):
    id:uuid.UUID
    dataset:str
    entry:dict
    exit:dict
    train:int=Field(default=180,ge=60,le=2000)
    test:int=Field(default=90,ge=30,le=1000)

def install(app,auth,connect,selected,datasets):
    router=APIRouter(prefix="/api/os",dependencies=[Depends(auth)])
    @router.get("/status")
    def status():
        migrate(connect)
        return {"version":"V7","mode":"paper research only","permissions":"single private operator","live_orders":False,
                "worker":"operator starts worker explicitly; bounded subprocess; not a heartbeat","ai":"Claude Code/Codex profiles configured; external launch not verified; Ollama optional"}
    @router.get("/library")
    def library():
        migrate(connect)
        with connect() as db:
            rows=db.execute("SELECT id,name,definition FROM private_strategies ORDER BY created_at DESC LIMIT 100").fetchall()
        return {"factory":proposals(24),"saved":[{"id":str(i),"name":n,"definition":d} for i,n,d in rows]}
    @router.post("/library")
    def save(q:Definition):
        from psycopg.types.json import Jsonb
        bars,meta=selected(q.dataset)
        data=flat(bars[-360:],meta["interval_ms"])
        try:
            compile_blocks(data,q.entry);compile_blocks(data,q.exit)
        except (ValueError,TypeError,KeyError) as e:raise HTTPException(400,str(e)[:200])
        migrate(connect);i=uuid.uuid4()
        with connect() as db:
            db.execute("INSERT INTO private_strategies(id,name,definition) VALUES (%s,%s,%s)",(i,q.name,Jsonb(q.model_dump())))
        return {"id":str(i)}
    @router.get("/jobs")
    def jobs():
        migrate(connect);return list_jobs(connect)
    @router.post("/jobs")
    def submit(q:Job):
        bars,meta=selected(q.dataset)
        try:
            payload=prepare(bars,meta,q.model_dump(exclude={"id"}))
            migrate(connect);state=enqueue(connect,q.id,payload)
        except (ValueError,TypeError,KeyError) as e:raise HTTPException(400,str(e)[:200])
        return {"id":str(q.id),"status":state}
    @router.get("/jobs/{job_id}")
    def detail(job_id:uuid.UUID):
        migrate(connect);r=job_detail(connect,job_id)
        if r is None:raise HTTPException(404,"Unknown job")
        return r
    @router.post("/jobs/{job_id}/cancel")
    def cancel_job(job_id:uuid.UUID):
        migrate(connect)
        if not cancel(connect,job_id):raise HTTPException(409,"Only queued jobs can be cancelled")
        return {"status":"cancelled"}
    @router.get("/intelligence/{dataset}")
    def market(dataset:str):
        bars,meta=selected(dataset)
        return {"source":meta,"regimes":regimes(bars[-360:],meta["interval_ms"])}
    @router.get("/replay/{dataset}")
    def replay_data(dataset:str,start:int=0,limit:int=30):
        bars,meta=selected(dataset)
        try: return {"source":meta,"frames":list(replay(bars,meta["interval_ms"],start,limit))}
        except ValueError as e:raise HTTPException(400,str(e))
    @router.get("/portfolio-demo")
    def portfolio_demo():
        a=fixture(180)
        b=[replace(x,open=x.open*2,close=x.close*2,high=x.high*2,low=x.low*2) for x in a]
        data={"DEMO-A":a,"DEMO-B":b};interval=3600000
        r=rebalance(data,{"DEMO-A":.25,"DEMO-B":.25},interval)
        return {"source":"synthetic scaled twin assets, not independent markets","portfolio":r,
                "market":intelligence(data,interval),"stress":stress(data,r,{"DEMO-A":-.2,"DEMO-B":-.2})}
    @router.get("/paper-replay/{dataset}")
    def paper(dataset:str,limit:int=120):
        if not 30<=limit<=500:raise HTTPException(400,"Invalid limit")
        bars,meta=selected(dataset);interval=meta["interval_ms"];s=Session(interval=interval)
        frames=[step(s,b,b.ts+interval) for b in bars[:limit]]
        return {"source":meta,"mode":"historical streaming replay, not live feed","frames":frames,"orders":s.orders}
    app.include_router(router)
