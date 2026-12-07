"""Read-only authenticated latest V11 report; no data import or execution route."""
import json,os,re
from pathlib import Path
from fastapi import APIRouter,Depends
def catalog(root):
    root=Path(root);path=root/"latest.json"
    if root.is_symlink() or path.is_symlink() or not path.is_file():return None
    try:
        with path.open("rb") as f:raw=f.read(256*1024+1)
        if len(raw)>256*1024:raise ValueError("Report budget")
        r=json.loads(raw)
        if not isinstance(r,dict) or r.get("schema")!=1 or r.get("mode")!="offline_intraday_research" or r.get("source") not in ("synthetic_fixture","kraken"):raise ValueError("Invalid report")
        if any(r.get(k) is not False for k in ("live_orders","live_connected","execution_allowed")):raise ValueError("Unsafe report")
        if not isinstance(r.get("id"),str) or not re.fullmatch(r"[a-f0-9]{64}",r["id"]):raise ValueError("Invalid id")
        if not isinstance(r.get("markets"),list) or not 1<=len(r["markets"])<=2 or not isinstance(r.get("recent"),list) or len(r["recent"])>20:raise ValueError("Invalid report shape")
        for m in r["markets"]:
            if not isinstance(m,dict) or m.get("symbol") not in ("BTC/USD","ETH/USD") or not isinstance(m.get("portfolios"),list) or len(m["portfolios"])>4:raise ValueError("Invalid market")
            for p in m["portfolios"]:
                if not isinstance(p,dict) or p.get("strategy") not in ("scalp_v9","trend_continuation","range_reversion","reversal_research") or not isinstance(p.get("curve"),list) or len(p["curve"])>121:raise ValueError("Invalid portfolio")
        for x in r["recent"]:
            if not isinstance(x,dict) or x.get("execution_allowed") is not False:raise ValueError("Invalid journal row")
        return r
    except (OSError,ValueError,TypeError):
        return None

def install_day_v11(app,auth):
    r=APIRouter(prefix="/api/day-v11",dependencies=[Depends(auth)])
    @r.get("/status")
    def status():
        root=Path(os.getenv("HISTORY_DIR","/data/history"))/"day-trading-v11"
        return {"mode":"offline_research","execution_allowed":False,"live_orders":False,"report":catalog(root),
                "note":"Locally published research summary. Verify full journal via operator CLI."}
    app.include_router(r)
