"""Private synthetic-only paper API. No market input or activation endpoint."""
from typing import Literal
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,ConfigDict,Field,model_validator
from .paper_store import create,read,list_sessions,command,Conflict

class Create(BaseModel):
    model_config=ConfigDict(extra="forbid")
    id:UUID

class Command(BaseModel):
    model_config=ConfigDict(extra="forbid")
    request_id:UUID
    expected_revision:int=Field(ge=0,le=1000,strict=True)
    action:Literal["advance","pause","resume","stop","test_stale"]
    count:int|None=Field(default=None,ge=1,le=40,strict=True)
    @model_validator(mode="after")
    def check_count(self):
        if (self.action=="advance")!=(self.count is not None):raise ValueError("Count only for advance")
        return self

def install_paper(app,auth,connect):
    r=APIRouter(prefix="/api/paper",dependencies=[Depends(auth)])
    @r.get("/status")
    def status():
        return {"mode":"synthetic_event_replay","market_feed_connected":False,"live_orders":False,
                "activation":"blocked","reason":"Provider rights, trusted feed, independent security and operational review pending",
                "engine":"F07","max_sessions":100}
    @r.get("/sessions")
    def sessions():return list_sessions(connect)
    @r.post("/sessions")
    def create_session(q:Create):
        try:return create(connect,q.id)
        except Conflict as e:raise HTTPException(409,str(e))
    @r.get("/sessions/{ident}")
    def detail(ident:UUID):
        try:return read(connect,ident)
        except KeyError:raise HTTPException(404,"Unknown paper session")
    @r.post("/sessions/{ident}/command")
    def execute(ident:UUID,q:Command):
        try:return command(connect,ident,q.request_id,q.expected_revision,q.action,q.count)
        except KeyError:raise HTTPException(404,"Unknown paper session")
        except (Conflict,ValueError) as e:raise HTTPException(409,str(e)[:200])
    app.include_router(r)
