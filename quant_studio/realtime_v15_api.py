"""Read-only authenticated view of the isolated synthetic runner."""
import json,os,time,re
from pathlib import Path
from fastapi import APIRouter,Depends
MAX_AGE=15
def status_report(root,now_ns=None):
    root=Path(root);path=root/"latest.json"
    base={"mode":"paced_synthetic_replay","market_feed_connected":False,"live_orders":False,
          "execution_allowed":False,"provider_authorized":False,"heartbeat":"not_started","age_seconds":None,"report":None}
    if root.is_symlink() or path.is_symlink():return base|{"heartbeat":"invalid"}
    if not path.is_file():return base
    try:
        with path.open("rb") as f:raw=f.read(256*1024+1)
        if len(raw)>256*1024:raise ValueError("Report budget")
        r=json.loads(raw)
        if not isinstance(r,dict) or r.get("schema")!=1 or r.get("engine")!="v15-continuous-paper-1" or r.get("mode")!="paced_synthetic_replay" or r.get("source")!="synthetic_fixture":raise ValueError("Invalid report")
        if any(r.get(k) is not False for k in ("live_orders","live_connected","execution_allowed","provider_authorized")):raise ValueError("Unsafe report")
        if r.get("status") not in ("ready","running","completed","fault") or type(r.get("cursor")) is not int or type(r.get("total")) is not int or not 0<=r["cursor"]<=r["total"]<=50000:raise ValueError("Cursor")
        if not isinstance(r.get("bots"),list) or len(r["bots"])!=4 or any(not isinstance(x,dict) for x in r["bots"]):raise ValueError("Bots")
        if not isinstance(r.get("recent"),list) or len(r["recent"])>30 or any(not isinstance(x,dict) or x.get("execution_allowed") is not False for x in r["recent"]):raise ValueError("Ledger")
        if not isinstance(r.get("context"),dict) or not isinstance(r["context"].get("closed_bars"),dict):raise ValueError("Context")
        if not isinstance(r.get("manifest_sha256"),str) or not re.fullmatch(r"[a-f0-9]{64}",r["manifest_sha256"]):raise ValueError("Manifest")
        age=((time.time_ns() if now_ns is None else now_ns)-int(r["published_ns"]))/1e9
        if age< -2:raise ValueError("Future heartbeat")
        return base|{"heartbeat":"fresh" if age<=MAX_AGE else "stale","age_seconds":round(max(0,age),2),"report":r}
    except (OSError,ValueError,TypeError,KeyError,OverflowError):return base|{"heartbeat":"invalid"}
def install_realtime_v15(app,auth):
    r=APIRouter(prefix="/api/realtime-v15",dependencies=[Depends(auth)])
    @r.get("/status")
    def status():
        root=Path(os.environ["V15_REPORT_DIR"]) if os.getenv("V15_REPORT_DIR") else Path(os.getenv("HISTORY_DIR","/data/history"))/"realtime-v15"
        return status_report(root)
    app.include_router(r)
