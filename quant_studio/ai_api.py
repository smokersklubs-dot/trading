"""Read-only deterministic reporting API; no external model or agent execution."""
from fastapi import APIRouter,Depends,HTTPException
from .performance_audit import audit_market

def install_ai_audit(app,auth,selected):
    r=APIRouter(prefix="/api/ai",dependencies=[Depends(auth)])
    @r.get("/audit/{dataset}")
    def audit(dataset:str):
        bars,meta=selected(dataset)
        try:
            return {"dataset":dataset,"source":meta,"scope":"latest up to 360 closed candles; descriptive only",
                    "model_connected":False,"audit":audit_market(bars[-360:],meta["interval_ms"])}
        except (ValueError,TypeError) as e:
            raise HTTPException(400,str(e)[:200])
    app.include_router(r)
