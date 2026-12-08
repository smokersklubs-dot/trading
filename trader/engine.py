"""Decision + Strategy + Multi-Bot Supervisor loop of the autonomous paper trader.

Timing (same convention as the V20 tournament, no lookahead):
  processing bar i = decisions from bars <= i-1 (closed), fills at bar i OPEN,
  mark-to-market and risk at bar i CLOSE. A halt raised at a close exits at the next open.
"""
import datetime as dt,time,hashlib,json
from decimal import Decimal as D
from market_v20.rules import catalog,flags,GROUPS,NAMES,WARMUP
from market_v20.tournament import SYMBOLS
from reporting.report import build as build_report
from . import ENGINE,FENCES,portfolio as pf,risk,learning,news as newsmod,decision as dm
from .market import contiguous_tail,check_quote

VARIANTS={c["id"]:c for c in catalog()}
RULE_INDEX={r:k for k,r in enumerate(NAMES)}
BOTS=tuple(b for b,_ in GROUPS)
DAY=86400

def utc_day(ts):return dt.datetime.fromtimestamp(ts,dt.timezone.utc).date().isoformat()

def chain(prev,feed,i):
    """Hash chain over every observed bar (both symbols) the session has used."""
    row=json.dumps([feed.ts(i)]+[list(feed.series[s][i]) for s in SYMBOLS],separators=(",",":"))
    return hashlib.sha256((prev+row).encode()).hexdigest()

def history_sha(feed,upto_ts):
    h=""
    for i in range(len(feed)):
        if feed.ts(i)>upto_ts:break
        h=chain(h,feed,i)
    return h

def period_ends(day):
    """Weekly report on Sundays (ISO week end), monthly report on the last day of the month."""
    d=dt.date.fromisoformat(day);out=[]
    if d.isoweekday()==7:out.append("weekly")
    if (d+dt.timedelta(days=1)).day==1:out.append("monthly")
    return out

class Trader:
    def __init__(self,store,feed,cfg=None,news_records=None):
        self.store=store;self.feed=feed;self.news=news_records
        cursor,state=store.load()
        if state is None:
            if cfg is None:raise ValueError("Configuration required for a new session")
            if cfg["source"]!=feed.source or cfg["interval_min"]!=feed.interval_min:raise ValueError("Config/feed mismatch")
            store.set_meta("config",cfg);store.set_meta("feed",{"source":feed.source,"interval_min":feed.interval_min,"label":feed.label})
            self.cfg=cfg;self.state=None;self._init()
        else:
            self.cfg=store.meta("config");self.state=state
            meta=store.meta("feed")
            if meta["source"]!=feed.source or meta["interval_min"]!=feed.interval_min:
                raise ValueError("This session was created with another data source/interval; never mixed")
            if "history_sha" in state and history_sha(feed,state["cursor_ts"])!=state["history_sha"]:
                raise ValueError("Bars already processed by this session have changed: refusing to continue (use a new session)")

    # ---- session start: initial selection on warm-up history (never traded) -------------
    def _init(self):
        cfg=self.cfg;f=self.feed
        if len(f)<WARMUP+2:raise ValueError("Not enough bars")
        start=next((i for i in range(len(f)) if f.ts(i)>=f.ts(0)+cfg["warmup_days"]*DAY),None)
        if start is None or start<WARMUP+20:raise ValueError("Not enough history for the warm-up selection")
        sel=learning.select(f.series,start,{**cfg,"learning_window_days":cfg["warmup_days"]})
        self.state={"engine":ENGINE,"source":f.source,"interval_min":f.interval_min,"created_at":int(time.time()),
            "cursor_index":start-1,"cursor_ts":f.ts(start-1),"portfolio":pf.new(cfg["initial_eur"]),
            "peak":cfg["initial_eur"],"max_drawdown_pct":"0","day":None,"day_start_equity":cfg["initial_eur"],
            "daily_block":False,"halt":None,"kill":False,"selection":dict(sel["selected"]),"evidence":sel.get("evidence",{}),"market":None,
            "bots":{b:{"status":"active","realized":"0","closed":0,"wins":0,"losses":0,"consecutive_losses":0,"disabled_reason":None} for b in BOTS},
            "learning":{"last_ts":f.ts(start-1),"proposal":None,"runs":1,"applied":1},
            "stats":{"bars":0,"entries":0,"exits":0,"refusals":{},"abstentions":0,"gaps":0},
            "history_sha":history_sha(f,f.ts(start-1))}
        last=f.series["BTC"][start-1];self.state["portfolio"]["marks"]={s:pf.fmt(pf.dec(f.series[s][start-1][4])) for s in SYMBOLS}
        ev=[{"ts":last[0],"kind":"session_started","source":f.source,"interval_min":f.interval_min,"label":f.label,**FENCES},
            {"ts":last[0],"kind":"initial_selection","selected":sel["selected"],"eligible":sel.get("eligible"),"evaluated":sel["evaluated"],"window":sel["window"],"reason":sel["reason"]}]
        self.store.commit(self.state["cursor_ts"],self.state,ev,self._snapshot(last[0]+f.step,ev))

    # ---- operator controls (applied at the start of the next bar) ------------------------
    def _controls(self,ts,events):
        s=self.state;done=[]
        for seq,kind,arg in self.store.pending_controls():
            done.append(seq)
            if kind=="kill":
                s["kill"]=True;events.append({"kind":"kill_switch","reason":"operator"})
            elif kind=="resume":
                eq=pf.equity(s["portfolio"])
                s["kill"]=False;s["halt"]=None;s["daily_block"]=False;s["peak"]=pf.fmt(eq)
                events.append({"kind":"resumed","reason":"operator","peak_reset_to":pf.fmt(eq)})
            elif kind in ("approve_learning","reject_learning"):
                prop=s["learning"]["proposal"]
                if not prop:events.append({"kind":"control_ignored","control":kind,"reason":"no_pending_proposal"});continue
                if kind=="approve_learning":self._apply_selection(prop["selected"],"operator_approved",events,prop.get("evidence"))
                else:events.append({"kind":"learning_rejected","proposal_ts":prop["ts"]})
                s["learning"]["proposal"]=None
            elif kind in ("reactivate_bot","pause_bot"):
                if arg not in s["bots"]:events.append({"kind":"control_ignored","control":kind,"reason":"unknown_bot"});continue
                b=s["bots"][arg]
                if kind=="reactivate_bot":b["status"]="active";b["consecutive_losses"]=0;b["disabled_reason"]=None
                else:b["status"]="paused"
                events.append({"kind":kind,"bot":arg})
        self.store.mark_controls(done)

    def _apply_selection(self,selected,how,events,evidence=None):
        old=self.state["selection"];self.state["selection"]=dict(selected);self.state["learning"]["applied"]+=1
        self.state["evidence"]=dict(evidence or {})
        events.append({"kind":"selection_applied","how":how,"previous":old,"selected":selected})

    # ---- one bar ----------------------------------------------------------------------
    def step(self,i):
        s=self.state;cfg=self.cfg;f=self.feed;p=s["portfolio"];step=f.step
        ts=f.ts(i)
        if i<=s["cursor_index"] or ts<=s["cursor_ts"]:return False   # idempotent replay
        if i!=s["cursor_index"]+1:raise ValueError("Bars must be processed in order")
        events=[];self._controls(ts,events)
        gap=ts-s["cursor_ts"]!=step
        if gap:s["stats"]["gaps"]+=1;events.append({"kind":"data_gap","missing_seconds":ts-s["cursor_ts"]-step})
        tail=contiguous_tail(f.series["BTC"],i,step)
        nb=newsmod.block(self.news,cfg["news_block_topics"],cfg["news_block_hours"],ts)
        fee,slip=cfg["fee_bps"],cfg["slippage_bps"]
        ok=not gap
        mk={"ts":ts,"regime":dm.regime(f.series["BTC"],i,f.interval_min,tail) if ok else None,
            "vol_ratio":{x:(dm.vol_ratio(f.series[x],i,tail) if ok else None) for x in SYMBOLS},
            "correlation":dm.correlation(f.series["BTC"],f.series["ETH"],i,tail) if ok else None}
        scans={x:(dm.scan(f.series[x],i,tail) if ok else ([],None)) for x in SYMBOLS}
        s["market"]={"ts":ts,"regime":mk["regime"],"correlation":None if mk["correlation"] is None else round(mk["correlation"],4),
                     "vol_ratio":{x:None if v is None else round(v,4) for x,v in mk["vol_ratio"].items()},"news_block":nb}
        exits=[];entries=[];basis=f.ts(i-1);evid=s.setdefault("evidence",{})
        # Execution model. "quote" (merged from paper_stream): fills only on a bid/ask observed after
        # the decision, within max_quote_age_s, capped by displayed depth that all bots share.
        qfill=cfg.get("fill_model","bar_open")=="quote"
        quote,qwhy=check_quote((f.quotes or {}).get(ts),ts,cfg.get("max_quote_age_s",120)) if qfill else (None,None)
        depth={x:{"bid":D(repr(float(quote[x]["bid_qty"]))),"ask":D(repr(float(quote[x]["ask_qty"])))} for x in SYMBOLS} if quote else None
        def raw_price(sym,side):
            return quote[sym]["ask" if side=="buy" else "bid"] if qfill else f.series[sym][i][1]
        def fill_info():
            return {"fill_model":"quote","quote_observed_s":quote["observed_s"]} if qfill else {"fill_model":"bar_open"}
        def why_now(bot,intent):
            e=evid.get(bot) or {}
            return {"regime":mk["regime"],"regime_bar_bps":(e.get("regime_bar_bps") or {}).get(mk["regime"]),
                    "in_sample_net_per_trade_pct":e.get("net_per_trade_pct"),"in_sample_win_rate_pct":e.get("win_rate_pct"),
                    "in_sample_average_loss_pct":e.get("average_loss_pct")}
        def decide(bot,sym,ident,fl,held,intent,reason):
            # Normalised intent (never an order): every selected slot is journaled, abstentions included.
            ev={"kind":"decision","bot":bot,"symbol":sym,"variant":ident,"signal":fl,"held":held,
                "intent":intent,"reason":reason,"decision_basis_ts":basis,"fill_at":"next_quote" if qfill else "next_open",
                "cost_bps":[fee,slip],"expected_net_return":None,"forecast_status":"not_calibrated",
                "context":{**why_now(bot,intent),"volatility_ratio":None if mk["vol_ratio"][sym] is None else round(mk["vol_ratio"][sym],4),
                          "scanner":scans[sym][0],"volume_ratio":(scans[sym][1] or {}).get("volume_ratio")}}
            if intent=="buy":
                size=pf.equity(p)*D(cfg["slot_fraction"])
                ev.update(size_eur=pf.fmt(size.quantize(D("0.01"))),max_loss_eur=pf.fmt(size.quantize(D("0.01"))),
                          exit_plan="rule keep-bit off, kill, halt or bot disabled -> sell at "+("the next observed bid" if qfill else "next open")+" (no guaranteed stop price)")
            events.append(ev)
        for bot in BOTS:
            ident=s["selection"].get(bot);n=VARIANTS[ident]["window_bars"] if ident else None
            for sym in SYMBOLS:
                holding=pf.key(bot,sym) in p["positions"]
                # Same per-variant signal byte the tournament uses: bit 1 = entry, bit 2 = keep.
                fl=flags(f.series[sym][i-n-1:i],n)[RULE_INDEX[VARIANTS[ident]["rule"]]] if ident and not gap and tail>=n+1 else None
                if holding:
                    reason=("risk_exit" if risk.must_exit(s,bot) else "no_selected_variant" if not ident
                            else "data_gap_exit" if fl is None else None if fl&2 else "rule_exit")
                    if reason:exits.append((bot,sym,reason,ident,fl))
                    decide(bot,sym,ident,fl,True,"sell" if reason else "hold",reason or "rule_keep")
                elif ident and fl is not None and fl&1:entries.append((bot,sym,ident,fl));decide(bot,sym,ident,fl,False,"buy","rule_entry")
                else:
                    s["stats"]["abstentions"]+=1
                    if ident:decide(bot,sym,ident,fl,False,"abstain","data_gap_or_short_history" if fl is None else "no_entry_signal")
        sold=set()
        for bot,sym,reason,ident,fl in exits:
            if qfill:
                qty=D(p["positions"][pf.key(bot,sym)]["qty"])
                hold=qwhy or ("insufficient_bid_depth" if qty>depth[sym]["bid"] else None)
                if hold:
                    # Position kept and marked; the exit is retried on the next bar. Never a phantom fill.
                    s["stats"]["deferred_exits"]=s["stats"].get("deferred_exits",0)+1
                    events.append({"kind":"exit_deferred","bot":bot,"symbol":sym,"variant":ident,"exit_reason":reason,"reason":hold});continue
            fill=pf.sell(p,bot,sym,raw_price(sym,"sell"),fee,slip,ts,reason)
            if fill:
                sold.add(sym)
                if qfill:depth[sym]["bid"]-=D(fill["qty"])
                s["stats"]["exits"]+=1;risk.after_trade(s,cfg,fill,events)
                events.append({"kind":"sell_fill",**fill,"variant":ident,"signal":fl,**fill_info()})
        for bot,sym,ident,fl in entries:
            mkb={**mk,"regime_unfavourable":dm.regime_unfavourable(evid.get(bot),mk["regime"],cfg["regime_min_bars"])}
            why=risk.entry_refusal(s,cfg,bot,sym,nb,not gap,mkb) or ("symbol_exit_same_bar" if sym in sold else None)
            budget=pf.equity(p)*D(cfg["slot_fraction"])
            if not why and qfill:
                why=qwhy or ("insufficient_ask_depth" if pf.buy_qty(p,raw_price(sym,"buy"),budget,fee,slip)>depth[sym]["ask"] else None)
            if why:
                s["stats"]["refusals"][why]=s["stats"]["refusals"].get(why,0)+1
                events.append({"kind":"refused","bot":bot,"symbol":sym,"variant":ident,"reason":why});continue
            fill=pf.buy(p,bot,sym,raw_price(sym,"buy"),budget,fee,slip,ts)
            if fill:
                if qfill:depth[sym]["ask"]-=D(fill["qty"])
                s["stats"]["entries"]+=1
                events.append({"kind":"buy_fill",**fill,"variant":ident,"signal":fl,"decision_basis_ts":f.ts(i-1),**fill_info()})
        for sym in SYMBOLS:
            hits,info=scans[sym]
            if not hits:continue
            mine=[e for e in events if e.get("symbol")==sym]
            bought=[e["bot"] for e in mine if e["kind"]=="buy_fill"]
            refused=sorted({e["reason"] for e in mine if e["kind"]=="refused"})
            wanted=[e for e in mine if e["kind"]=="decision" and e["intent"]=="buy"]
            response=("paper_buy" if bought else "refused" if refused else "no_strategy_entry_signal" if not wanted else "not_filled")
            s["stats"]["opportunities"]=s["stats"].get("opportunities",0)+1
            events.append({"kind":"opportunity","symbol":sym,"signals":hits,**info,"regime":mk["regime"],
                           "news_block":nb,"response":response,"bots_bought":bought,"refusal_reasons":refused,
                           "reason":",".join(hits)})
        pf.mark(p,{sym:f.series[sym][i][4] for sym in SYMBOLS})
        close_ts=ts+step;day=utc_day(close_ts-1);risk.evaluate_close(s,cfg,events,day)
        # Learning: trailing window ending at this closed bar; effective from the next bar.
        if ts-s["learning"]["last_ts"]>=cfg["learning_every_days"]*DAY:
            sel=learning.select(f.series,i+1,cfg);s["learning"]["last_ts"]=ts;s["learning"]["runs"]+=1
            prop={"ts":ts,"selected":sel["selected"],"evidence":sel.get("evidence",{}),"eligible":sel.get("eligible"),"evaluated":sel["evaluated"],"window":sel["window"],"reason":sel["reason"],"top":sel.get("top",[])[:5]}
            events.append({"kind":"learning_run",**{k:v for k,v in prop.items() if k not in ("top","evidence")},"mode":cfg["learning_mode"],"changes":sel["selected"]!=s["selection"]})
            if sel["selected"]==s["selection"]:s["evidence"]=sel.get("evidence",{})   # same variants, refreshed evidence
            else:
                if cfg["learning_mode"]=="auto_paper":self._apply_selection(sel["selected"],"auto_paper",events,sel.get("evidence"))
                else:s["learning"]["proposal"]=prop
        s["cursor_index"]=i;s["cursor_ts"]=ts;s["stats"]["bars"]+=1
        if "history_sha" in s:s["history_sha"]=chain(s["history_sha"],f,i)
        for e in events:e.setdefault("ts",ts)
        last_of_day=i==len(f)-1 or utc_day(f.ts(i+1)+step-1)!=day
        # Snapshots are stamped at the bar CLOSE so a bar belongs to the day it closes in.
        snap=self._snapshot(close_ts,events) if (f.interval_min>=60 or close_ts%3600==0 or events or last_of_day) else None
        reports=[(k,day,self._daily(day,snap,k)) for k in ["daily"]+period_ends(day)] if last_of_day else []
        self.store.commit(ts,s,events,snap,reports)
        return True

    def run(self,max_bars=None):
        done=0
        for i in range(self.state["cursor_index"]+1,len(self.feed)):
            if max_bars is not None and done>=max_bars:break
            if self.step(i):done+=1
        return done

    # ---- reporting ----------------------------------------------------------------------
    def _snapshot(self,ts,events):
        s=self.state;p=s["portfolio"]
        bots={}
        for b,info in s["bots"].items():
            latent=sum((D(v["qty"])*D(p["marks"][v["symbol"]])-D(v["basis"]) for v in p["positions"].values() if v["bot"]==b),D(0))
            bots[b]={"status":info["status"] if s["selection"].get(b) or info["status"]!="active" else "not_evaluated",
                     "pnl_eur":pf.fmt(D(info["realized"])+latent),"variant":s["selection"].get(b)}
        pos=[{"bot":v["bot"],"symbol":v["symbol"],"qty":v["qty"],"basis_eur":v["basis"],"marked_value_eur":pf.fmt(D(v["qty"])*D(p["marks"][v["symbol"]]))} for v in p["positions"].values()]
        ev=[{"kind":e["kind"],"reason":e.get("reason")} for e in events if e["kind"] in ("buy_fill","sell_fill","refused","exit_deferred","global_halt","kill_switch","opportunity")]
        ev=[{**e,"kind":"global_halt"} if e["kind"]=="kill_switch" else e for e in ev]
        return {"ts":ts,"source":s["source"],"initial_eur":p["initial"],"equity_eur":pf.fmt(pf.equity(p)),"cash_eur":p["cash"],
                "fees_eur":p["fees"],"bots":bots,"positions":pos,"events":ev}

    def _daily(self,day,snap,kind="daily"):
        start=int(dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc).timestamp())
        back={"daily":4,"weekly":10,"monthly":35}[kind]
        snaps=[x for x in self.store.snapshots(since=start-back*DAY)]
        if snap and (not snaps or snaps[-1]["ts"]<snap["ts"]):snaps.append(snap)
        s=self.state
        services={"trader":"processed_bar","engine":ENGINE,"last_bar_ts":s["cursor_ts"],"halt":s["halt"],"kill":s["kill"]}
        research={"learning_runs":s["learning"]["runs"],"selections_applied":s["learning"]["applied"],
                  "pending_proposal":bool(s["learning"]["proposal"]),"selection":s["selection"],
                  "news":newsmod.summary(self.news,self.cfg["news_block_topics"],self.cfg["news_block_hours"],s["cursor_ts"])}
        return build_report(snaps,kind,day,now=s["cursor_ts"]+self.feed.step,services=services,research=research)

def feed_status(s,feed,store):
    """No live market connection exists in this engine: say exactly what feeds it."""
    close=s["cursor_ts"]+s["interval_min"]*60
    stale=store.events(1,kinds=("feed_stale","feed_resumed"))
    return {"connected_live":False,"mode":{"synthetic_fixture":"synthetic_fixture","historical_replay":"local_reviewed_files"}.get(s["source"],s["source"]),
            "last_bar_close_ts":close,"stale":bool(stale and stale[0]["kind"]=="feed_stale"),
            "note":"Bars come from local files or a fixture; no exchange connection, no download."}

def view(store):
    """Read-only status for the terminal/API. Never mutates the session."""
    cursor,s=store.load()
    if s is None:return None
    p=s["portfolio"];cfg=store.meta("config");feed=store.meta("feed")
    with pf.ctx():
        eq=pf.equity(p)
        bots=[]
        for b,info in s["bots"].items():
            pos=[v for v in p["positions"].values() if v["bot"]==b]
            latent=sum((D(v["qty"])*D(p["marks"][v["symbol"]])-D(v["basis"]) for v in pos),D(0))
            bots.append({"bot":b,"status":info["status"],"variant":s["selection"].get(b),"realized_eur":info["realized"],
                         "unrealized_eur":pf.fmt(latent),"closed":info["closed"],"wins":info["wins"],"losses":info["losses"],
                         "consecutive_losses":info["consecutive_losses"],"disabled_reason":info["disabled_reason"],
                         "positions":[v["symbol"] for v in pos],"evidence":(s.get("evidence") or {}).get(b)})
        return {"engine":s["engine"],"source":s["source"],"label":feed.get("label"),"interval_min":s["interval_min"],
            "cursor_ts":s["cursor_ts"],"initial_eur":p["initial"],"equity_eur":pf.fmt(eq),"cash_eur":p["cash"],
            "marked_exposure_eur":pf.fmt(pf.marked(p)),"realized_eur":p["realized"],"unrealized_eur":pf.fmt(pf.unrealized(p)),
            "fees_eur":p["fees"],"slippage_eur":p["slippage"],"orders":p["orders"],"max_drawdown_pct":s["max_drawdown_pct"],
            "halt":s["halt"],"kill":s["kill"],"daily_block":s["daily_block"],"selection":s["selection"],"bots":bots,
            "positions":list(p["positions"].values()),"marks":p["marks"],"stats":s["stats"],"market":s.get("market"),
            "feed":feed_status(s,feed,store),
            "execution":{"fill_model":cfg.get("fill_model","bar_open"),"max_quote_age_s":cfg.get("max_quote_age_s",120),
                         "deferred_exits":s["stats"].get("deferred_exits",0)},
            "learning":{"mode":cfg["learning_mode"],"runs":s["learning"]["runs"],"applied":s["learning"]["applied"],"proposal":s["learning"]["proposal"]},
            "limits":{k:cfg.get(k) for k in ("slot_fraction","max_exposure","symbol_cap","drawdown_halt","daily_loss_limit","bot_loss_limit","max_consecutive_losses","vol_spike_ratio","correlation_threshold","correlated_exposure_cap","regime_filter","fee_bps","slippage_bps","cost_reference")},
            **FENCES}
