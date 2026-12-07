"""Authenticated read-only V14 summary. No agent, job or order command routes."""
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
        if not isinstance(r,dict) or r.get("schema")!=1 or r.get("mode")!="offline_strategy_research" or r.get("source")!="synthetic_fixture":raise ValueError("Invalid report")
        if any(r.get(k) is not False for k in ("live_orders","live_connected","execution_allowed","promotion_allowed","reserved_evaluated","agent_execution_verified")):raise ValueError("Unsafe report")
        if not isinstance(r.get("id"),str) or not re.fullmatch(r"[a-f0-9]{64}",r["id"]):raise ValueError("Invalid id")
        if r.get("policy_count")!=192 or r.get("optimizer_trials")!=384:raise ValueError("Invalid trial budget")
        if r.get("final_status") not in ("rejected","human_review_required"):raise ValueError("Invalid status")
        for key,limit in (("walk_forward",2),("development_top",10),("recent",20)):
            rows=r.get(key)
            if not isinstance(rows,list) or len(rows)>limit or any(not isinstance(x,dict) or x.get("execution_allowed") is not False for x in rows):raise ValueError("Invalid excerpt")
        if len(r["walk_forward"])!=2:raise ValueError("Missing fold")
        return r
    except (OSError,ValueError,TypeError):return None
def install_research_v14(app,auth):
    r=APIRouter(prefix="/api/research-v14",dependencies=[Depends(auth)])
    @r.get("/status")
    def status():
        root=Path(os.getenv("HISTORY_DIR","/data/history"))/"research-v14"
        return {"mode":"offline_strategy_research","execution_allowed":False,"promotion_allowed":False,
            "agent_execution_verified":False,"report":catalog(root),
            "note":"Published local report only; human review required. No optimizer or AI invocation from HTTP."}
    app.include_router(r)
