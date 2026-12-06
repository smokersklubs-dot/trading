"""Transactional persistence for the explicitly synthetic F07 driver."""
from .paper_f07 import new_state,advance,control,ENGINE

class Conflict(ValueError):pass

def migrate(connect):
    import os
    if os.getenv('SKLUBS_SCHEMA_MANAGED')=='1':return
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(7192029)")
        db.execute("""CREATE TABLE IF NOT EXISTS paper_sessions(
            id UUID PRIMARY KEY, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            revision INTEGER NOT NULL DEFAULT 0 CHECK(revision>=0), state JSONB NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS paper_commands(
            id BIGSERIAL PRIMARY KEY, session_id UUID NOT NULL REFERENCES paper_sessions(id),
            request_id UUID NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            request JSONB NOT NULL,response JSONB NOT NULL,UNIQUE(session_id,request_id))""")
        db.execute("""CREATE TABLE IF NOT EXISTS paper_events(
            id BIGSERIAL PRIMARY KEY,session_id UUID NOT NULL REFERENCES paper_sessions(id),
            revision INTEGER NOT NULL, ordinal INTEGER NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(), detail JSONB NOT NULL,
            UNIQUE(session_id,revision,ordinal))""")

def create(connect,ident):
    from psycopg.types.json import Jsonb
    migrate(connect)
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(7192030)")
        old=db.execute("SELECT revision,state FROM paper_sessions WHERE id=%s",(ident,)).fetchone()
        if old:return {"id":str(ident),"revision":old[0],"state":old[1]}
        if db.execute("SELECT count(*) FROM paper_sessions").fetchone()[0]>=100:
            raise Conflict("Demo session storage limit reached")
        s=new_state()
        db.execute("INSERT INTO paper_sessions(id,state) VALUES (%s,%s)",(ident,Jsonb(s)))
        return {"id":str(ident),"revision":0,"state":s}

def list_sessions(connect):
    migrate(connect)
    with connect() as db:
        rows=db.execute("SELECT id,revision,state,created_at FROM paper_sessions ORDER BY created_at DESC,id LIMIT 100").fetchall()
    return [{"id":str(i),"revision":r,"status":s["status"],"cursor":s["cursor"],"created_at":t.isoformat()} for i,r,s,t in rows]

def read(connect,ident):
    migrate(connect)
    with connect() as db:
        row=db.execute("SELECT revision,state FROM paper_sessions WHERE id=%s FOR SHARE",(ident,)).fetchone()
        if row is None:raise KeyError("Unknown session")
        events=db.execute("SELECT revision,ordinal,detail FROM paper_events WHERE session_id=%s ORDER BY revision DESC,ordinal DESC LIMIT 50",(ident,)).fetchall()
        fills=db.execute("SELECT detail->'fill' FROM paper_events WHERE session_id=%s AND detail ? 'fill' ORDER BY revision DESC,ordinal DESC LIMIT 100",(ident,)).fetchall()
    return {"id":str(ident),"revision":row[0],"state":row[1],
            "events":[{"revision":r,"ordinal":o,**d} for r,o,d in events],"fills":[f[0] for f in fills]}

def command(connect,ident,request_id,expected,action,count=None):
    from psycopg.types.json import Jsonb
    request={"expected":expected,"action":action,"count":count}
    migrate(connect)
    with connect() as db:
        row=db.execute("SELECT revision,state FROM paper_sessions WHERE id=%s FOR UPDATE",(ident,)).fetchone()
        if row is None:raise KeyError("Unknown session")
        previous=db.execute("SELECT request,response FROM paper_commands WHERE session_id=%s AND request_id=%s",(ident,request_id)).fetchone()
        if previous:
            if previous[0]!=request:raise Conflict("Idempotency key already used with another request")
            return {**previous[1],"duplicate":True}
        revision,state=row
        if expected!=revision:raise Conflict("Session changed; reload before next command")
        if revision>=1000:raise Conflict("Session command limit reached")
        if state.get("engine")!=ENGINE:raise Conflict("Incompatible engine version; preserve session")
        s,events=advance(state,count) if action=="advance" else control(state,action)
        new_revision=revision+1
        response={"id":str(ident),"revision":new_revision,"state":s,"duplicate":False}
        db.execute("UPDATE paper_sessions SET revision=%s,state=%s WHERE id=%s",(new_revision,Jsonb(s),ident))
        for ordinal,detail in enumerate(events):
            db.execute("INSERT INTO paper_events(session_id,revision,ordinal,detail) VALUES (%s,%s,%s,%s)",(ident,new_revision,ordinal,Jsonb(detail)))
        db.execute("INSERT INTO paper_commands(session_id,request_id,request,response) VALUES (%s,%s,%s,%s)",(ident,request_id,Jsonb(request),Jsonb(response)))
        return response
