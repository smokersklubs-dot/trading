"""Read-only authenticated latest report. No order command routes."""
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
        if not isinstance(r,dict) or r.get("schema")!=1 or r.get("mode")!="offline_execution_research" or r.get("source") not in ("synthetic_fixture","kraken"):raise ValueError("Invalid report")
        if any(r.get(k) is not False for k in ("live_orders","live_connected","execution_allowed")):raise ValueError("Unsafe report")
        if not isinstance(r.get("id"),str) or not re.fullmatch(r"[a-f0-9]{64}",r["id"]):raise ValueError("Invalid id")
        if not isinstance(r.get("profiles"),list) or len(r["profiles"])!=3 or not isinstance(r.get("recent"),list) or len(r["recent"])>20:raise ValueError("Invalid report shape")
        for p in r["profiles"]:
            if not isinstance(p,dict) or p.get("profile") not in ("market_reference","limit_reference","market_stress") or not isinstance(p.get("bots"),list) or len(p["bots"])>8 or not isinstance(p.get("counts"),dict):raise ValueError("Invalid profile")
        per=r.get("recent_by_profile")
        if not isinstance(per,dict) or set(per)!={"market_reference","limit_reference","market_stress"} or any(not isinstance(v,list) or len(v)>20 for v in per.values()):raise ValueError("Invalid excerpt")
        for rows in [r["recent"],*per.values()]:
            if any(not isinstance(x,dict) or x.get("execution_allowed") is not False for x in rows):raise ValueError("Invalid event")
        return r
    except (OSError,ValueError,TypeError):return None
def install_execution_v13(app,auth):
    r=APIRouter(prefix="/api/execution-v13",dependencies=[Depends(auth)])
    @r.get("/status")
    def status():
        root=Path(os.getenv("HISTORY_DIR","/data/history"))/"execution-v13"
        return {"mode":"offline_research","execution_allowed":False,"live_orders":False,"report":catalog(root),
                "note":"Locally published research summary. Verify full journal via CLI."}
    app.include_router(r)
