"""Authenticated synthetic-only V12 commands; clients cannot supply prices/signals."""
from typing import Literal
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,ConfigDict,Field,model_validator
from .multi_bot_store import create,read,list_sessions,command,Conflict

class Create(BaseModel):
    model_config=ConfigDict(extra="forbid")
    id:UUID
class Bot(BaseModel):
    model_config=ConfigDict(extra="forbid")
    id:str=Field(pattern=r"^[a-z0-9-]{1,24}$")
    name:str=Field(min_length=1,max_length=40)
    strategy:Literal["scalp_v9","trend_continuation","range_reversion","reversal_research"]
    symbol:Literal["BTC/USD","ETH/USD"]
    allocation_bps:int=Field(ge=100,le=1000,strict=True)
    priority:int=Field(ge=1,le=100,strict=True)
class Command(BaseModel):
    model_config=ConfigDict(extra="forbid")
    request_id:UUID
    expected_revision:int=Field(ge=0,le=256,strict=True)
    action:Literal["create_bot","start","advance","activate","pause","stop","global_stop"]
    config:Bot|None=None
    bot_id:str|None=Field(default=None,pattern=r"^[a-z0-9-]{1,24}$")
    count:int|None=Field(default=None,ge=1,le=12,strict=True)
    @model_validator(mode="after")
    def check_fields(self):
        if (self.action=="create_bot")!=(self.config is not None):raise ValueError("Config only for create_bot")
        if (self.action in ("activate","pause","stop"))!=(self.bot_id is not None):raise ValueError("Bot ID required only for individual controls")
        if (self.action=="advance")!=(self.count is not None):raise ValueError("Count only for advance")
        return self

def install_multi_bot(app,auth,connect):
    r=APIRouter(prefix="/api/bots-v12",dependencies=[Depends(auth)])
    @r.get("/status")
    def status():
        return {"mode":"synthetic_multi_bot","source":"scripted_fixture_intents","market_feed_connected":False,
          "live_orders":False,"execution_allowed":False,"autonomous_runner":False,
          "max_bots":8,"max_sessions":50,"max_ticks":72}
    @r.get("/sessions")
    def sessions():return list_sessions(connect)
    @r.post("/sessions")
    def create_session(q:Create):
        try:return create(connect,q.id)
        except Conflict as e:raise HTTPException(409,str(e))
    @r.get("/sessions/{ident}")
    def detail(ident:UUID):
        try:return read(connect,ident)
        except KeyError:raise HTTPException(404,"Unknown session")
    @r.post("/sessions/{ident}/command")
    def execute(ident:UUID,q:Command):
        try:return command(connect,ident,q.request_id,q.expected_revision,q.action,
            q.config.model_dump() if q.config else None,q.bot_id,q.count)
        except KeyError:raise HTTPException(404,"Unknown session")
        except (Conflict,ValueError) as e:raise HTTPException(409,str(e)[:200])
    app.include_router(r)
