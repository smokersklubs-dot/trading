"""Private read-only latest scanner summary; no bot execution or data upload."""
import json,os
from pathlib import Path
from fastapi import APIRouter,Depends
def catalog(root):
    root=Path(root);path=root/"latest.json"
    if root.is_symlink() or path.is_symlink() or not path.is_file():return None
    try:
        with path.open("rb") as f:raw=f.read(256*1024+1)
        if len(raw)>256*1024:raise ValueError("Summary too large")
        r=json.loads(raw)
        if not isinstance(r,dict) or r.get("schema")!=1 or r.get("mode")!="offline_research" or r.get("source") not in ("synthetic_fixture","kraken"):
            raise ValueError("Invalid report")
        if any(r.get(k) is not False for k in ("live_orders","live_connected","execution_allowed")):raise ValueError("Unsafe report")
        if not isinstance(r.get("markets"),list) or not 1<=len(r["markets"])<=2 or not isinstance(r.get("recent"),list) or len(r["recent"])>20 or not isinstance(r.get("ranking"),dict):raise ValueError("Invalid report shape")
        return r
    except (OSError,ValueError,TypeError):
        return None
def install_opportunity_v9(app,auth):
    r=APIRouter(prefix="/api/opportunity-v9",dependencies=[Depends(auth)])
    @r.get("/status")
    def status():
        root=Path(os.getenv("HISTORY_DIR","/data/history"))/"opportunity-v9"
        return {"mode":"offline_research","live_orders":False,"execution_allowed":False,"report":catalog(root),
                "note":"Published local summary; verify full journal using operator CLI. No current market signal."}
    app.include_router(r)
