"""SKLUBS Autonomous Trader CLI (paper only). Databases and reports must live outside the repo.

  python -m trader run --db ~/.sklubs/trader.db --synthetic demo-effect
  python -m trader run --db ... --btc BTC.csv --eth ETH.csv --review-btc r.json --review-eth r.json \
      --interval 1440 --fee-bps 26 --slippage-bps 5 --cost-reference "..." --confirm-reviewed [--follow 60]
      [--fill-model quote --quotes QUOTES.json]   (synthetic sessions: --quotes synthetic)
  python -m trader status|journal|report|kill|resume|approve-learning|reject-learning --db ...
"""
import argparse,json,os,sys,time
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
    return with_quotes(_bars(a),a)

def with_quotes(f,a):
    if not a.quotes:return f
    if a.quotes=="synthetic":
        if not a.synthetic:raise SystemExit("Synthetic quotes are only allowed with a synthetic fixture")
        return market.synthetic_quotes(f)
    if a.synthetic:raise SystemExit("A synthetic fixture cannot be mixed with a quote file")
    return market.load_quotes(private(a.quotes,True),f)

def _bars(a):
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
            if not f.exists():f.write_text(markdown(st.report(kind,day)),encoding="utf-8")

def main(argv=None):
    if hasattr(sys.stdout,"reconfigure"):sys.stdout.reconfigure(encoding="utf-8")   # reports contain non-ASCII
    ap=argparse.ArgumentParser(prog="python -m trader")
    sub=ap.add_subparsers(dest="cmd",required=True)
    r=sub.add_parser("run",help="create or resume a paper session and process available closed bars")
    r.add_argument("--db",required=True);r.add_argument("--synthetic",choices=sorted(market.SYNTHETIC))
    for x in ("btc","eth","review-btc","review-eth","cost-reference","news-journal","reports-dir","quotes"):r.add_argument("--"+x)
    for x in ("interval","fee-bps","slippage-bps","max-bars","follow","max-quote-age"):r.add_argument("--"+x,type=int)
    r.add_argument("--fill-model",choices=config.FILL_MODELS)
    r.add_argument("--learning-mode",choices=config.LEARNING_MODES)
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
        overrides={k:v for k,v in (("fee_bps",a.fee_bps),("slippage_bps",a.slippage_bps),("cost_reference",a.cost_reference),("learning_mode",a.learning_mode),("fill_model",a.fill_model),("max_quote_age_s",a.max_quote_age)) if v is not None}
        cfg=None if st.load()[1] else config.build(f.source,f.interval_min,overrides)
        records=news.load_journal(private(a.news_journal,True)) if a.news_journal else None
        t=engine.Trader(st,f,cfg,records);stale=False
        while True:
            n=t.run(a.max_bars);write_reports(st,a.reports_dir)
            if a.follow and not a.synthetic:
                # Watchdog: no new closed bar for 2 intervals -> journal it; entries cannot happen without new bars.
                step=t.feed.step;late=int(time.time())-(t.state["cursor_ts"]+step)
                if n==0 and late>2*step and not stale:
                    stale=True;st.note([{"ts":int(time.time()),"kind":"feed_stale","late_seconds":late,"reason":"no_new_closed_bar"}])
                elif n>0 and stale:
                    stale=False;st.note([{"ts":int(time.time()),"kind":"feed_resumed","reason":"new_closed_bar"}])
            if a.follow:
                # Liveness for supervisors: rewritten every loop even when no new bar arrived.
                hb=db.with_name(db.name+".heartbeat");hb.write_text(str(int(time.time())),encoding="ascii")
            v=engine.view(st)
            print(json.dumps({"processed_bars":n,"equity_eur":v["equity_eur"],"orders":v["orders"],"halt":v["halt"],"kill":v["kill"],"cursor_ts":v["cursor_ts"]}))
            if not a.follow:break
            time.sleep(max(5,a.follow))
            if not a.synthetic:      # reload the growing operator-reviewed files; never downloads
                t.feed=feed_from(a)
                if a.news_journal:t.news=news.load_journal(private(a.news_journal,True))
        return 0
    if a.cmd in ("status","journal","report"):
        st=store.Store(db,readonly=True)
        if a.cmd=="status":print(json.dumps(engine.view(st),indent=2))
        elif a.cmd=="journal":
            for e in reversed(st.events(a.limit) if a.decisions else st.events(a.limit,exclude=("decision",))):print(json.dumps(e))
        else:
            day=a.day or (st.report_days(1,a.kind) or [None])[0]
            rep=st.report(a.kind,day) if day else None
            print(markdown(rep) if rep else f"No {a.kind} report yet (not available, not zero).")
        return 0
    st=store.Store(db)
    if a.cmd=="resume" and not a.confirm:raise SystemExit("resume clears the halt/kill latch and resets the drawdown peak: add --confirm")
    kind=a.cmd.replace("-","_")
    st.request(kind,getattr(a,"bot",None))
    print(f"{kind} recorded; applied at the start of the next processed bar.")
    return 0

if __name__=="__main__":sys.exit(main())
