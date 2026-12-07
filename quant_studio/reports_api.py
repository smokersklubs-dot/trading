"""Read-only daily / weekly / monthly reports. Missing data stays missing, never 0 EUR.

Snapshots come from REPORT_SNAPSHOTS (a private JSON-lines ledger outside the
repository) or, when unset, from a labelled synthetic V12 demo session.
"""
import datetime as dt,json,os,re
from functools import lru_cache
from pathlib import Path
from fastapi import APIRouter,Depends,HTTPException
from reporting.report import build,markdown,from_v12_view,KINDS
from quant_studio import multi_bot_v12 as m

DEMO_DAY="2026-12-07";MAX_BYTES=64*1024*1024
DAY_RE=re.compile(r"\d{4}-\d{2}-\d{2}")

@lru_cache(maxsize=1)
def demo_snapshots():
    day0=int(dt.datetime.fromisoformat(DEMO_DAY+"T00:00:00+00:00").timestamp())
    s=m.new_state()
    for i,(sym,strat) in enumerate((("BTC/USD","trend_continuation"),("ETH/USD","scalp_v9"))):
        s,_=m.control(s,"create_bot",{"id":f"bot-{i+1}","name":f"Bot {i+1}","strategy":strat,"symbol":sym,"allocation_bps":800,"priority":10-i})
        s,_=m.control(s,"activate",bot_id=f"bot-{i+1}")
    s,_=m.control(s,"start")
    snaps=[from_v12_view(m.view(s),day0-10)]
    for k in range(6):
        s,rows=m.control(s,"advance",count=12)
        snaps.append(from_v12_view(m.view(s),day0+14400*(k+1),events=rows))
    return tuple(json.dumps(x) for x in snaps)

def snapshots():
    v=os.getenv("REPORT_SNAPSHOTS")
    if not v: return [json.loads(x) for x in demo_snapshots()],"demo"
    p=Path(v)
    if p.is_symlink() or not p.is_file() or p.stat().st_size>MAX_BYTES: raise HTTPException(503,"Configured snapshot ledger unavailable")
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()],"private"

def install_reports(app,auth):
    router=APIRouter(prefix="/api/reports",dependencies=[Depends(auth)])
    @router.get("/meta")
    def meta():
        configured=bool(os.getenv("REPORT_SNAPSHOTS"))
        return {"origin":"private" if configured else "demo","default_day":dt.datetime.now(dt.timezone.utc).date().isoformat() if configured else DEMO_DAY,
                "kinds":list(KINDS),"execution_allowed":False}
    @router.get("/{kind}/{day}")
    def report(kind:str,day:str):
        if kind not in KINDS or not DAY_RE.fullmatch(day): raise HTTPException(400,"Invalid report kind or day")
        try: dt.date.fromisoformat(day)
        except ValueError: raise HTTPException(400,"Invalid day")
        snaps,origin=snapshots()
        try: r=build(snaps,kind,day)
        except (ValueError,KeyError,TypeError,ArithmeticError) as e: raise HTTPException(409,"Snapshot ledger rejected: "+str(e)[:120])
        return {**r,"origin":origin,"markdown":markdown(r)}
    app.include_router(router)
