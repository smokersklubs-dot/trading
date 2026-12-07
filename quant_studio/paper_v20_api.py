"""Authenticated, read-only view of V20 synthetic service summaries.

No database access, HTTP paths, orders or control over the paper process.
"""
import json,os,re,time,stat,math
from pathlib import Path
from decimal import Decimal
MAX_AGE=12
MAX_BYTES=256*1024
MONEY=re.compile(r"-?[0-9]{1,24}(?:\.[0-9]{1,80})?\Z")
def money(x,nullable=False):
    if x is None and nullable:return
    if not isinstance(x,str) or not MONEY.fullmatch(x):raise ValueError("Money field")
def bounded_int(x,lo,hi):
    if type(x) is not int or not lo<=x<=hi:raise ValueError("Integer field")
def read_status(root,now_ns=None):
    base={"mode":"synthetic_paper","heartbeat":"not_started","age_seconds":None,
          "market_feed_connected":False,"live_orders":False,"promotion_allowed":False,"real_capital_eur":0,"snapshot":None}
    if root is None:return base
    root=Path(root);path=root/"latest.json"
    try:
        if root.is_symlink() or path.is_symlink():raise ValueError("Report path")
        if not path.exists():return base
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):raise ValueError("Report type")
            raw=f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise ValueError("Report size")
        def bad_number(v):raise ValueError("Non-finite JSON")
        r=json.loads(raw,parse_constant=bad_number)
        if not isinstance(r,dict) or r.get("schema")!=1 or r.get("service")!="v20-paper-service-1" or r.get("source")!="synthetic_fixture":
            raise ValueError("Report identity")
        if r.get("status") not in ("running","completed","stopped","fault"):raise ValueError("Status")
        if any(r.get(k) is not False for k in ("market_feed_connected","live_orders","promotion_allowed")) or type(r.get("real_capital_eur")) is not int or r["real_capital_eur"]!=0:raise ValueError("Unsafe envelope")
        if not isinstance(r.get("instance_id"),str) or not re.fullmatch(r"[a-f0-9]{32}",r["instance_id"]):raise ValueError("Process instance")
        elapsed=r.get("process_elapsed_s")
        if type(elapsed) not in (int,float) or not math.isfinite(elapsed) or elapsed<0:raise ValueError("Process elapsed")
        t=r["published_ns"]
        if not isinstance(t,str) or not re.fullmatch(r"[0-9]{1,20}",t):raise ValueError("Heartbeat")
        age=((time.time_ns() if now_ns is None else now_ns)-int(t))/1e9
        if age< -2:raise ValueError("Future heartbeat")
        # Do not present an expired report as current account value.
        if age>MAX_AGE:return base|{"heartbeat":"stale","age_seconds":round(age,2)}
        s=r["report"]
        if not isinstance(s,dict) or s.get("engine")!="v20-observed-paper-1" or s.get("mode")!="incremental_synthetic_paper" or s.get("source")!="synthetic_fixture":
            raise ValueError("Snapshot")
        if any(s.get(k) is not False for k in ("live_orders","live_connected","promotion_allowed","independent_review_completed")) or type(s.get("real_capital_eur")) is not int or s["real_capital_eur"]!=0:raise ValueError("Unsafe snapshot")
        bounded_int(s["observations"],0,300);bounded_int(s["orders"],0,20000)
        if r["status"]=="completed" and (s["observations"]!=300 or s.get("fault")):raise ValueError("False completion")
        for k in ("initial_eur","cash_eur","realized_eur","fees_eur","max_drawdown_fraction"):money(s[k])
        for k in ("equity_eur","net_pnl_eur","unrealized_eur"):money(s[k],True)
        if s["initial_eur"]!="10000" or Decimal(s["cash_eur"])<0:raise ValueError("Cash")
        for k,m in (("positions",20),("pending",20),("event_counts",20)):
            if not isinstance(s[k],dict) or len(s[k])>m:raise ValueError("Snapshot shape")
        for k,m in (("bot_ranking_descriptive",10),("daily_marks",30),("recent",40)):
            if not isinstance(s[k],list) or len(s[k])>m or any(not isinstance(x,dict) for x in s[k]):raise ValueError("Snapshot list")
        for b in s["bot_ranking_descriptive"]:
            if not isinstance(b.get("bot"),str) or not isinstance(b.get("policy"),str):raise ValueError("Bot")
            for k in ("realized","unrealized_eur","net_pnl_eur","fees"):money(b[k])
            bounded_int(b["orders"],0,20000)
            if type(b.get("quarantined")) is not bool:raise ValueError("Bot state")
        for p in s["positions"].values():
            if not isinstance(p,dict) or p.get("symbol") not in ("BTC","ETH"):raise ValueError("Position")
            money(p["qty"]);money(p["cost_basis"])
        for d in s["daily_marks"]:
            money(d["pnl_eur"]);money(d["fees_eur"])
            if d.get("coverage")!="observed_marks_only_not_full_day":raise ValueError("Daily coverage")
        if type(s.get("halted")) is not bool or type(s.get("marks_stale")) is not bool:raise ValueError("Risk state")
        if not isinstance(s.get("journal_head"),str) or not re.fullmatch("[a-f0-9]{64}",s["journal_head"]):raise ValueError("Journal head")
        return base|{"heartbeat":"fresh","age_seconds":round(max(0,age),2),"snapshot":r}
    except (OSError,ValueError,TypeError,KeyError,OverflowError,ArithmeticError,AttributeError):return base|{"heartbeat":"invalid"}

def install_paper_v20(app,auth):
    from fastapi import APIRouter,Depends
    r=APIRouter(prefix="/api/paper-v20",dependencies=[Depends(auth)])
    @r.get("/status")
    def status():
        return read_status(os.environ.get("V20_REPORT_DIR"))
    app.include_router(r)
