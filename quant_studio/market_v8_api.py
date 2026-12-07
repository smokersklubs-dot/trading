"""Read-only local archive summaries. No writes or subscription endpoint."""
import json,os
from pathlib import Path
from fastapi import APIRouter,Depends
SYMBOLS=("BTC/USD","ETH/USD")

def read_catalog(root):
    root=Path(root)
    if root.is_symlink():return []
    out=[]
    for symbol in SYMBOLS:
        path=root/("status-"+symbol.replace("/","-")+".json")
        if not path.is_file() or path.is_symlink():continue
        try:
            with path.open("rb") as f:raw=f.read(256*1024+1)
            if len(raw)>256*1024:raise ValueError("Summary too large")
            r=json.loads(raw)
            if not isinstance(r,dict) or r.get("schema")!=1 or r.get("symbol")!=symbol or r.get("source") not in ("synthetic_fixture","kraken") or r.get("capture_state") not in ("closed_observed_window","incomplete_or_gap"):raise ValueError("Invalid archive summary")
            if r.get("live_connected") is not False or r.get("live_orders") is not False:raise ValueError("Unexpected status")
            out.append(r)
        except (OSError,ValueError,TypeError):
            out.append({"symbol":symbol,"capture_state":"summary_unavailable","source":"unknown"})
    return out

def install_market_v8(app,auth):
    r=APIRouter(prefix="/api/market-data-v8",dependencies=[Depends(auth)])
    @r.get("/status")
    def status():
        root=Path(os.getenv("HISTORY_DIR","/data/history"))/"market-v8"
        return {"mode":"archive_inspection_only","market_feed_connected":False,"live_orders":False,
                "reports":read_catalog(root),"note":"Locally published archival summaries; API does not independently verify every file. No current market connection."}
    app.include_router(r)
