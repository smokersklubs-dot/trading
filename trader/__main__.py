"""SKLUBS Autonomous Trader CLI (paper only). Databases and reports must live outside the repo.

  python -m trader run --db ~/.sklubs/trader.db --synthetic demo-effect
  python -m trader run --db ... --btc BTC.csv --eth ETH.csv --review-btc r.json --review-eth r.json \
      --interval 1440 --fee-bps 26 --slippage-bps 5 --cost-reference "..." --confirm-reviewed [--follow 60]
  python -m trader status|journal|report|kill|resume|approve-learning|reject-learning --db ...
"""
import argparse,json,os,sys,tempfile,time
from pathlib import Path
from reporting.report import markdown
from . import config,market,store,engine,news

def private(path,must_exist=False):
    original=Path(path).expanduser()
    if original.is_symlink():raise SystemExit("Symlink refused")
    p=original.resolve();repo=Path(__file__).resolve().parents[1]
    if p==repo or repo in p.parents:raise SystemExit("Private databases, data and reports must be outside the repository")
    if must_exist and not p.exists():raise SystemExit(f"Not found: {p}")
    return p

def read_json(path):
    p=private(path,True)
    if p.stat().st_size>128*1024:raise SystemExit("JSON budget")
    return json.loads(p.read_bytes())

def feed_from(a):
    if a.synthetic:return market.synthetic(a.synthetic)
    if not a.confirm_reviewed:raise SystemExit("Reviewed local files require --confirm-reviewed (operator rights and costs reviewed)")
    reviews={"BTC":read_json(a.review_btc),"ETH":read_json(a.review_eth)}
    return market.reviewed({"BTC":private(a.btc,True),"ETH":private(a.eth,True)},reviews,a.interval)

def write_reports(st,out):
    if not out:return
    d=private(out);d.mkdir(parents=True,exist_ok=True)
    for kind in ("daily","weekly","monthly"):
        for day in st.report_days(400,kind):
            f=d/f"{kind}-{day}.md"
            body=markdown(st.report(kind,day))
            if not f.exists() or f.read_text(encoding="utf-8")!=body:
                atomic_private_text(f,body)

def atomic_private_text(path,body):
    """Publish an operational file without exposing a partially written body."""
    path=private(path)
    if path.is_symlink():raise ValueError("Unsafe output path")
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",dir=path.parent,prefix=".trader-",encoding="utf-8",delete=False) as out:
            temp=Path(out.name);out.write(body);out.flush();os.fsync(out.fileno())
        os.replace(temp,path)
    finally:
        if temp is not None and temp.exists():temp.unlink()

def heartbeat(db,t,processed):
    """Process liveness only; a finished fixture is never a live market feed."""
    mode=("fixture_complete" if t.feed.source=="synthetic_fixture" and t.state["cursor_index"]==len(t.feed)-1
          else "processed_bars" if processed else "waiting_for_bars")
    atomic_private_text(str(db)+".heartbeat.json",json.dumps({"updated_at":int(time.time()),"pid":os.getpid(),
                        "source":t.feed.source,"mode":mode,"connected_live":False}))
    return mode

def main(argv=None):
    if hasattr(sys.stdout,"reconfigure"):sys.stdout.reconfigure(encoding="utf-8")   # reports contain non-ASCII
    ap=argparse.ArgumentParser(prog="python -m trader")
    sub=ap.add_subparsers(dest="cmd",required=True)
    r=sub.add_parser("run",help="create or resume a paper session and process available closed bars")
    r.add_argument("--db",required=True);r.add_argument("--synthetic",choices=sorted(market.SYNTHETIC))
    for x in ("btc","eth","review-btc","review-eth","cost-reference","news-journal","reports-dir"):r.add_argument("--"+x)
    for x in ("interval","fee-bps","slippage-bps","max-bars","follow"):r.add_argument("--"+x,type=int)
    r.add_argument("--learning-mode",choices=config.LEARNING_MODES)
    r.add_argument("--execution-mode",choices=config.EXECUTION_MODES,
                   help="next_open (default) or bid_ask_fixture (fictional closed-bar/quote replay only)")
    r.add_argument("--confirm-reviewed",action="store_true")
    for name in ("status","journal","kill","resume","approve-learning","reject-learning"):
        c=sub.add_parser(name);c.add_argument("--db",required=True)
        if name=="journal":c.add_argument("--limit",type=int,default=30);c.add_argument("--decisions",action="store_true")
        if name=="resume":c.add_argument("--confirm",action="store_true")
    for name in ("reactivate-bot","pause-bot"):
        c=sub.add_parser(name);c.add_argument("--db",required=True);c.add_argument("bot")
    c=sub.add_parser("report");c.add_argument("--db",required=True);c.add_argument("--day");c.add_argument("--kind",choices=("daily","weekly","monthly"),default="daily")
    a=ap.parse_args(argv)
    db=private(a.db,a.cmd!="run")
    if a.cmd=="run":
        if a.reports_dir:private(a.reports_dir)        # refuse repo paths before touching anything
        f=feed_from(a);st=store.Store(db)
        try:
            st.acquire_writer()  # before deciding whether this is a new session
            overrides={k:v for k,v in (("fee_bps",a.fee_bps),("slippage_bps",a.slippage_bps),("cost_reference",a.cost_reference),
                                      ("learning_mode",a.learning_mode),("execution_mode",a.execution_mode)) if v is not None}
            exists=st.load()[1] is not None
            if exists:
                saved=st.meta("config")
                if any(v!=saved.get(k,config.DEFAULTS.get(k)) for k,v in overrides.items()):
                    raise ValueError("Session settings are immutable; use a new database to change costs or execution mode")
            cfg=None if exists else config.build(f.source,f.interval_min,overrides)
            records=news.load_journal(private(a.news_journal,True)) if a.news_journal else None
            t=engine.Trader(st,f,cfg,records);stale=False
            while True:
                n=t.run(a.max_bars);write_reports(st,a.reports_dir)
                if a.follow and not a.synthetic:
                    # No new closed bar for 2 intervals: journal it, never invent a price.
                    step=t.feed.step;late=int(time.time())-(t.state["cursor_ts"]+step)
                    if n==0 and late>2*step and not stale:
                        stale=True;st.note([{"ts":int(time.time()),"kind":"feed_stale","late_seconds":late,"reason":"no_new_closed_bar"}])
                    elif n>0 and stale:
                        stale=False;st.note([{"ts":int(time.time()),"kind":"feed_resumed","reason":"new_closed_bar"}])
                mode=heartbeat(db,t,n);v=engine.view(st)
                print(json.dumps({"processed_bars":n,"equity_eur":v["equity_eur"],"orders":v["orders"],"halt":v["halt"],
                                  "kill":v["kill"],"cursor_ts":v["cursor_ts"],"mode":mode,"execution_mode":v["execution_mode"]}),flush=True)
                if not a.follow:break
                time.sleep(max(5,a.follow))
                if not a.synthetic:      # reload operator-reviewed files; preserve the observed prefix
                    updated=feed_from(a)
                    if engine.history_sha(updated,t.state["cursor_ts"])!=t.state["history_sha"]:
                        raise ValueError("Processed history changed during follow; refusing to continue")
                    t.feed=updated
                    if a.news_journal:t.news=news.load_journal(private(a.news_journal,True))
        finally:st.close()
        return 0
    if a.cmd in ("status","journal","report"):
        st=store.Store(db,readonly=True)
        try:
            if a.cmd=="status":print(json.dumps(engine.view(st),indent=2))
            elif a.cmd=="journal":
                for e in reversed(st.events(a.limit) if a.decisions else st.events(a.limit,exclude=("decision",))):print(json.dumps(e))
            else:
                day=a.day or (st.report_days(1,a.kind) or [None])[0]
                rep=st.report(a.kind,day) if day else None
                print(markdown(rep) if rep else f"No {a.kind} report yet (not available, not zero).")
        finally:st.close()
        return 0
    st=store.Store(db)
    if a.cmd=="resume" and not a.confirm:raise SystemExit("resume clears the halt/kill latch and resets the drawdown peak: add --confirm")
    kind=a.cmd.replace("-","_")
    try:st.request(kind,getattr(a,"bot",None))
    finally:st.close()
    print(f"{kind} recorded; applied at the next processed market event (no fabricated liquidation).")
    return 0

if __name__=="__main__":
    try:sys.exit(main())
    except (ValueError,store.WriterLockError,store.StaleStateError,store.ControlConflictError) as exc:
        print("Trader blocked: "+str(exc),file=sys.stderr);sys.exit(1)
