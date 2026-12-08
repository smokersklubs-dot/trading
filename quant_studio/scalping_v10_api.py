"""Read-only authenticated published research summary. No activation endpoint."""
import json,os,re
from pathlib import Path
from fastapi import APIRouter,Depends
def catalog(root):
    root=Path(root);path=root/"latest.json"
    if root.is_symlink() or path.is_symlink() or not path.is_file():return None
    try:
        with path.open("rb") as f:raw=f.read(256*1024+1)
        if len(raw)>256*1024:raise ValueError("Summary too large")
        r=json.loads(raw)
        if not isinstance(r,dict) or r.get("schema")!=1 or r.get("mode")!="offline_scalping_research" or r.get("source") not in ("synthetic_fixture","kraken"):raise ValueError("Invalid report")
        if any(r.get(k) is not False for k in ("live_orders","live_connected","execution_allowed")):raise ValueError("Unsafe report")
        if not isinstance(r.get("id"),str) or not re.fullmatch(r"[a-f0-9]{64}",r["id"]):raise ValueError("Invalid id")
        for key,limit in (("markets",2),("profiles",3),("recent",20)):
            if not isinstance(r.get(key),list) or len(r[key])>limit or not all(isinstance(x,dict) for x in r[key]):raise ValueError("Invalid list")
        if len(r["profiles"])!=3 or not 1<=len(r["markets"])<=2:raise ValueError("Invalid report size")
        for row in r["recent"]:
            if row.get("status") not in ("closed","refused","open_unresolved") or row.get("execution_allowed") is not False or not isinstance(row.get("microstructure"),dict):
                raise ValueError("Invalid trial")
        return r
    except (OSError,ValueError,TypeError):
        return None

def install_scalping_v10(app,auth):
    r=APIRouter(prefix="/api/scalping-v10",dependencies=[Depends(auth)])
    @r.get("/status")
    def status():
        root=Path(os.getenv("HISTORY_DIR","/data/history"))/"scalping-v10"
        return {"mode":"offline_research","execution_allowed":False,"live_orders":False,"report":catalog(root),
                "note":"Published local report only; verify full journal using operator CLI."}
    app.include_router(r)
