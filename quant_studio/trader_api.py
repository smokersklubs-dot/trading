"""Terminal routes for the autonomous paper trader. Read-only, except the kill switch,
which can only STOP the session (resume stays a CLI operator command)."""
import os
from fastapi import APIRouter,Depends,HTTPException,Query
from trader import FENCES,engine,store

def _db():
    path=os.getenv("TRADER_DB")
    return path if path and os.path.isfile(path) else None

def _open(readonly=True):
    path=_db()
    if not path:raise HTTPException(404,"No trader session configured (TRADER_DB)")
    try:return store.Store(path,readonly=readonly)
    except (OSError,ValueError) as e:raise HTTPException(409,"Trader database unavailable")

def install_trader(app,auth):
    router=APIRouter(prefix="/api/trader",dependencies=[Depends(auth)])
    @router.get("/status")
    def status():
        if not _db():return {"configured":False,**FENCES}
        st=_open()
        try:v=engine.view(st)
        finally:st.close()
        return {"configured":v is not None,"session":v,**FENCES}
    @router.get("/journal")
    def journal(limit:int=Query(100,ge=1,le=500),decisions:bool=False):
        # Per-slot decision intents are journaled every bar; hidden unless asked for.
        st=_open()
        try:return {"events":st.events(limit) if decisions else st.events(limit,exclude=("decision",))}
        finally:st.close()
    @router.get("/equity")
    def equity():
        st=_open()
        try:snaps=st.snapshots()
        finally:st.close()
        step=max(1,len(snaps)//400)
        pts=snaps[::step]+([snaps[-1]] if snaps and (len(snaps)-1)%step else [])
        return {"points":[{"ts":s["ts"],"equity_eur":s["equity_eur"],"fees_eur":s["fees_eur"]} for s in pts],"source":snaps[0]["source"] if snaps else None}
    @router.get("/report/{day}")
    def report(day:str):
        st=_open()
        try:r=st.report("daily",day)
        finally:st.close()
        if r is None:raise HTTPException(404,"No report for this day (not available, not zero)")
        return r
    @router.post("/kill")
    def kill():
        st=_open(readonly=False)
        try:st.request("kill")
        finally:st.close()
        return {"recorded":True,"applies":"next processed market event; exits require an eligible price and liquidity",**FENCES}
    app.include_router(router)
