"""Persistent private research queue. PostgreSQL transactions, bounded jobs, no order routes."""
import hashlib,json,uuid
from dataclasses import asdict
from datetime import datetime
from .walkforward import compile_blocks,walkforward
from .lab import flat

def fingerprint(bars):
    raw=json.dumps([asdict(b) for b in bars],sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()

def migrate(connect):
    import os
    if os.getenv('SKLUBS_SCHEMA_MANAGED')=='1':return
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(7192026)")
        db.execute("""CREATE TABLE IF NOT EXISTS experiment_jobs(
          id UUID PRIMARY KEY, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          status TEXT NOT NULL CHECK(status IN ('queued','running','done','failed','cancelled')),
          payload JSONB NOT NULL, result JSONB, error TEXT, lease UUID,
          lease_until TIMESTAMPTZ)""")
        db.execute("CREATE INDEX IF NOT EXISTS experiment_jobs_status ON experiment_jobs(status,created_at)")
        db.execute("""CREATE TABLE IF NOT EXISTS private_strategies(
          id UUID PRIMARY KEY, name TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          definition JSONB NOT NULL)""")

def enqueue(connect,job_id,payload):
    from psycopg.types.json import Jsonb
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(7192027)")
        old=db.execute("SELECT status,payload FROM experiment_jobs WHERE id=%s",(job_id,)).fetchone()
        if old:
            if old[1]!=payload: raise ValueError("Idempotency key already used for different request")
            return old[0]
        if db.execute("SELECT count(*) FROM experiment_jobs WHERE status IN ('queued','running')").fetchone()[0]>=24:
            raise ValueError("Queue capacity reached")
        db.execute("INSERT INTO experiment_jobs(id,status,payload) VALUES (%s,'queued',%s)",(job_id,Jsonb(payload)))
        return "queued"

def claim(connect):
    token=uuid.uuid4()
    with connect() as db:
        db.execute("""UPDATE experiment_jobs SET status='failed',error='Worker lease expired',updated_at=now()
                      WHERE status='running' AND lease_until<now()""")
        row=db.execute("""SELECT id,payload FROM experiment_jobs WHERE status='queued'
                         ORDER BY created_at,id FOR UPDATE SKIP LOCKED LIMIT 1""").fetchone()
        if not row:return None
        db.execute("UPDATE experiment_jobs SET status='running',lease=%s,lease_until=now()+interval '20 minutes',updated_at=now() WHERE id=%s",(token,row[0]))
        return row[0],token,row[1]

def finish(connect,job_id,lease,result=None,error=None):
    from psycopg.types.json import Jsonb
    with connect() as db:
        row=db.execute("""UPDATE experiment_jobs SET status=%s,result=%s,error=%s,updated_at=now()
                         WHERE id=%s AND lease=%s AND status='running' AND lease_until>=now()
                         RETURNING id""",("failed" if error else "done",Jsonb(result) if result is not None else None,error,job_id,lease)).fetchone()
        return row is not None

def cancel(connect,job_id):
    with connect() as db:
        return db.execute("UPDATE experiment_jobs SET status='cancelled',updated_at=now() WHERE id=%s AND status='queued' RETURNING id",(job_id,)).fetchone() is not None

def list_jobs(connect):
    with connect() as db:
        rows=db.execute("SELECT id,status,created_at,updated_at,payload->>'dataset',error FROM experiment_jobs ORDER BY created_at DESC LIMIT 50").fetchall()
    return [{"id":str(i),"status":s,"created_at":c.isoformat(),"updated_at":u.isoformat(),"dataset":d,"error":e} for i,s,c,u,d,e in rows]

def job_detail(connect,job_id):
    with connect() as db:
        row=db.execute("SELECT status,payload,result,error FROM experiment_jobs WHERE id=%s",(job_id,)).fetchone()
    return None if row is None else dict(zip(("status","payload","result","error"),row))

def prepare(bars,meta,request):
    bars=bars[-5000:]
    interval=meta["interval_ms"]
    train,test=request.get("train",180),request.get("test",90)
    if type(train) is not int or type(test) is not int or not 60<=train<=2000 or not 30<=test<=1000:
        raise ValueError("Invalid walk-forward windows")
    if len(bars)<train+test: raise ValueError("Insufficient bars for requested windows")
    data=flat(bars,interval)
    compile_blocks(data,request["entry"]);compile_blocks(data,request["exit"])
    return {**request,"train":train,"test":test,"data_sha256":fingerprint(bars),"source":meta,"engine":"F03-walkforward-1"}

def execute(bars,meta,payload):
    bars=bars[-5000:]
    if fingerprint(bars)!=payload["data_sha256"] or meta!=payload["source"]:
        raise ValueError("Dataset changed since submission")
    r=walkforward(bars,payload["entry"],payload["exit"],train=payload.get("train",180),test=payload.get("test",90),interval=meta["interval_ms"])
    return {"source":meta,"data_sha256":payload["data_sha256"],"engine":payload["engine"],"result":r}
