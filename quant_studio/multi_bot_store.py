"""Atomic V12 state and command journal in the existing dedicated PostgreSQL."""
from .multi_bot_v12 import new_state,control,view,ENGINE

class Conflict(ValueError):pass

def migrate(connect):
    import os
    if os.getenv("SKLUBS_SCHEMA_MANAGED")=="1":return
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(7192040)")
        db.execute("""CREATE TABLE IF NOT EXISTS bot_sessions(
            id UUID PRIMARY KEY, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            revision INTEGER NOT NULL DEFAULT 0 CHECK(revision>=0), state JSONB NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS bot_commands(
            id BIGSERIAL PRIMARY KEY, session_id UUID NOT NULL REFERENCES bot_sessions(id),
            request_id UUID NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            request JSONB NOT NULL,response JSONB NOT NULL,UNIQUE(session_id,request_id))""")
        db.execute("""CREATE TABLE IF NOT EXISTS bot_events(
            id BIGSERIAL PRIMARY KEY, session_id UUID NOT NULL REFERENCES bot_sessions(id),
            revision INTEGER NOT NULL, ordinal INTEGER NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            detail JSONB NOT NULL, UNIQUE(session_id,revision,ordinal))""")

def create(connect,ident):
    from psycopg.types.json import Jsonb
    migrate(connect)
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(7192041)")
        row=db.execute("SELECT revision,state FROM bot_sessions WHERE id=%s",(ident,)).fetchone()
        if row:return {"id":str(ident),"revision":row[0],"state":view(row[1])}
        if db.execute("SELECT count(*) FROM bot_sessions").fetchone()[0]>=50:raise Conflict("V12 demo session limit reached")
        s=new_state();db.execute("INSERT INTO bot_sessions(id,state) VALUES (%s,%s)",(ident,Jsonb(s)))
        return {"id":str(ident),"revision":0,"state":view(s)}

def list_sessions(connect):
    migrate(connect)
    with connect() as db:
        rows=db.execute("SELECT id,revision,state->>'status',state->>'tick',created_at FROM bot_sessions ORDER BY created_at DESC,id LIMIT 50").fetchall()
    return [{"id":str(i),"revision":r,"status":s,"tick":int(t),"created_at":at.isoformat()} for i,r,s,t,at in rows]

def read(connect,ident):
    migrate(connect)
    with connect() as db:
        row=db.execute("SELECT revision,state FROM bot_sessions WHERE id=%s FOR SHARE",(ident,)).fetchone()
        if row is None:raise KeyError("Unknown session")
        events=db.execute("SELECT revision,ordinal,detail FROM bot_events WHERE session_id=%s ORDER BY revision DESC,ordinal DESC LIMIT 100",(ident,)).fetchall()
    return {"id":str(ident),"revision":row[0],"state":view(row[1]),
        "events":[{"revision":r,"ordinal":o,**d} for r,o,d in events]}

def command(connect,ident,request_id,expected,action,config=None,bot_id=None,count=None):
    from psycopg.types.json import Jsonb
    req={"expected":expected,"action":action,"config":config,"bot_id":bot_id,"count":count}
    migrate(connect)
    with connect() as db:
        row=db.execute("SELECT revision,state FROM bot_sessions WHERE id=%s FOR UPDATE",(ident,)).fetchone()
        if row is None:raise KeyError("Unknown session")
        old=db.execute("SELECT request,response FROM bot_commands WHERE session_id=%s AND request_id=%s",(ident,request_id)).fetchone()
        if old:
            if old[0]!=req:raise Conflict("Idempotency key already used")
            return {**old[1],"duplicate":True}
        revision,state=row
        if expected!=revision:raise Conflict("Revision changed; reload session")
        if revision>=256 or state.get("engine")!=ENGINE:raise Conflict("Session budget or incompatible engine")
        state,events=control(state,action,config,bot_id,count)
        revision+=1
        response={"id":str(ident),"revision":revision,"state":view(state),"duplicate":False}
        db.execute("UPDATE bot_sessions SET revision=%s,state=%s WHERE id=%s",(revision,Jsonb(state),ident))
        for ordinal,detail in enumerate(events):
            db.execute("INSERT INTO bot_events(session_id,revision,ordinal,detail) VALUES (%s,%s,%s,%s)",(ident,revision,ordinal,Jsonb(detail)))
        db.execute("INSERT INTO bot_commands(session_id,request_id,request,response) VALUES (%s,%s,%s,%s)",(ident,request_id,Jsonb(req),Jsonb(response)))
        return response
