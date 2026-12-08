"""Pure report builder. No network, no wallet access, no order capability."""
import datetime as dt
from decimal import Decimal as D

KINDS={"daily":1,"weekly":7,"monthly":None}
SOURCES={"synthetic_fixture","historical_replay","real_time_paper"}
MAX_SERIES=500
STALE_SECONDS=2*3600
FENCES={"execution_allowed":False,"real_money":False,"leverage":False}

def window(kind,day):
    """UTC [start,end) for a report ending on ISO `day` (inclusive)."""
    if kind not in KINDS: raise ValueError("Report kind")
    d=dt.date.fromisoformat(day)
    end=dt.datetime.combine(d+dt.timedelta(days=1),dt.time(),tzinfo=dt.timezone.utc)
    if kind=="monthly":
        start=dt.datetime(d.year,d.month,1,tzinfo=dt.timezone.utc)
        nxt=dt.datetime(d.year+(d.month==12),d.month%12+1,1,tzinfo=dt.timezone.utc)
        end=nxt
    else:
        start=end-dt.timedelta(days=KINDS[kind])
    return int(start.timestamp()),int(end.timestamp())

def _s(v):
    """Plain decimal notation (never 0E-16 style exponents)."""
    return format(v,"f")

def _num(x,field):
    v=D(str(x))
    if not v.is_finite(): raise ValueError("Non-finite "+field)
    return v

def validate(snaps):
    if not isinstance(snaps,list): raise ValueError("Snapshots list")
    previous=None;sources=set()
    for s in snaps:
        if not isinstance(s,dict) or type(s.get("ts")) is not int: raise ValueError("Snapshot timestamp")
        if previous is not None and s["ts"]<=previous: raise ValueError("Snapshots must be strictly chronological")
        previous=s["ts"]
        if s.get("source") not in SOURCES: raise ValueError("Snapshot source label required")
        sources.add(s["source"])
        for f in ("equity_eur","cash_eur","fees_eur","initial_eur"): _num(s[f],f)
        if _num(s["cash_eur"],"cash")<0: raise ValueError("Negative cash in snapshot")
    if len(sources)>1: raise ValueError("Mixed data sources in one report")
    return sources.pop() if sources else None

def build(snaps,kind,day,*,now=None,services=None,research=None):
    source=validate(snaps)
    start,end=window(kind,day)
    base=[s for s in snaps if s["ts"]<=start]
    inside=[s for s in snaps if start<s["ts"]<=end]
    upto=base[-1:]+inside
    last=upto[-1] if upto else None
    out={"kind":kind,"day":day,"window_utc":[start,end],"source":source,
         "source_is_simulation":source!="real_time_paper" if source else None,
         "snapshots_in_window":len(inside),**FENCES,"missing":[]}
    def missing(field,reason):
        out[field]=None;out["missing"].append({"field":field,"reason":reason})
    if last is None:
        out["data_status"]="no_data"
        for f in ("initial_eur","current_equity_eur","period_pnl_eur","cumulative_pnl_eur","period_fees_eur","cash_eur"):
            missing(f,"no snapshot at or before window end")
        out.update(bot_ranking=[],open_positions=[],disabled_bots=[],risks=[],refused_opportunities=None,orders=None,equity_series=[])
    else:
        initial=_num(last["initial_eur"],"initial");eq=_num(last["equity_eur"],"equity")
        out["initial_eur"]=_s(initial);out["current_equity_eur"]=_s(eq);out["cash_eur"]=_s(_num(last["cash_eur"],"cash"))
        out["cumulative_pnl_eur"]=_s(eq-initial)
        # Observed snapshots only (baseline + window), for charts; nothing is interpolated.
        out["equity_series"]=[{"ts":x["ts"],"equity_eur":_s(_num(x["equity_eur"],"equity")),"fees_eur":_s(_num(x["fees_eur"],"fees"))} for x in upto[-MAX_SERIES:]]
        if base:
            b=base[-1]
            out["period_pnl_eur"]=_s(eq-_num(b["equity_eur"],"equity"))
            out["period_fees_eur"]=_s(_num(last["fees_eur"],"fees")-_num(b["fees_eur"],"fees"))
        else:
            missing("period_pnl_eur","no baseline snapshot at or before window start")
            missing("period_fees_eur","no baseline snapshot at or before window start")
        stamp=now if now is not None else end
        stale=min(stamp,end)-last["ts"]>STALE_SECONDS
        events=[e for s in inside for e in s.get("events",[])]
        out["orders"]=sum(1 for e in events if e.get("kind") in ("buy_fill","sell_fill"))
        out["refused_opportunities"]=sum(1 for e in events if e.get("kind")=="refused")
        out["scanner_detections"]=sum(1 for e in events if e.get("kind")=="opportunity")
        out["risks"]=sorted({e.get("reason") for e in events if e.get("kind") in ("global_halt","unresolved","exit_deferred") and e.get("reason")})
        bots=last.get("bots",{})
        before=base[-1].get("bots",{}) if base else {}
        ranking=[]
        for ident,b in sorted(bots.items()):
            pnl=_num(b["pnl_eur"],"bot pnl")
            row={"bot":ident,"status":b.get("status"),"cumulative_pnl_eur":_s(pnl)}
            row["period_pnl_eur"]=_s(pnl-_num(before[ident]["pnl_eur"],"bot pnl")) if ident in before else None
            ranking.append(row)
        ranking.sort(key=lambda r:(r["period_pnl_eur"] is None,-D(r["period_pnl_eur"] or 0),r["bot"]))
        out["bot_ranking"]=ranking
        out["disabled_bots"]=[r["bot"] for r in ranking if r["status"] in ("stopped","disabled")]
        out["open_positions"]=last.get("positions",[])
    out["services"]=services if services is not None else None
    if services is None: out["missing"].append({"field":"services","reason":"no service health probe supplied"})
    out["ai_research"]=research if research is not None else None
    if research is None: out["missing"].append({"field":"ai_research","reason":"no agent research journal supplied"})
    if last is not None:
        # Status is decided after every section, so a missing one can never read as complete.
        out["data_status"]="stale" if stale else ("partial" if out["missing"] else "complete")
    return out

def from_v12_view(view,ts,source="synthetic_fixture",events=()):
    """Adapter for quant_studio.multi_bot_v12.view(); keeps the source label."""
    bots={i:{"status":b["status"],"pnl_eur":_s(D(b["realized"])+D(b["unrealized"]))} for i,b in view["bots"].items()}
    positions=[{"bot":i,"symbol":b["symbol"],"qty":b["qty"],"marked_value_eur":b["marked_value"]}
               for i,b in view["bots"].items() if D(b["qty"])>0]
    return {"ts":ts,"source":source,"initial_eur":"10000","equity_eur":view["equity"],"cash_eur":view["cash"],
            "fees_eur":view["fees"],"bots":bots,"positions":positions,"events":list(events)}

def markdown(r):
    def v(x): return "**not available**" if x is None else x
    lines=[f"# {r['kind'].capitalize()} report — {r['day']}","",
           f"> Source: `{r['source']}` — simulation: {r['source_is_simulation']}. Fictional capital only, no real money, no leverage.","",
           f"Data status: **{r['data_status']}** ({r['snapshots_in_window']} snapshots in window)","",
           "| Item | Value |","|---|---|"]
    for k,label in (("initial_eur","Initial fictional capital (EUR)"),("current_equity_eur","Current equity (EUR)"),
                    ("period_pnl_eur","P&L over period (EUR)"),("cumulative_pnl_eur","Cumulative P&L (EUR)"),
                    ("period_fees_eur","Fictional fees over period (EUR)"),("orders","Simulated fills"),
                    ("refused_opportunities","Refused opportunities"),("scanner_detections","Scanner detections (drop, rise, breakout, volume)")):
        lines.append(f"| {label} | {v(r.get(k))} |")
    lines+=["","## Bot ranking","","| Bot | Status | Period P&L | Cumulative P&L |","|---|---|---|---|"]
    st=lambda x:"not evaluated (no qualified variant, cash)" if x=="not_evaluated" else x
    lines+=[f"| {b['bot']} | {st(b['status'])} | {v(b['period_pnl_eur'])} | {b['cumulative_pnl_eur']} |" for b in r["bot_ranking"]] or ["| — | — | — | — |"]
    lines+=["",f"Open positions: {len(r['open_positions'])}. Disabled bots: {', '.join(r['disabled_bots']) or 'none'}. Risks: {', '.join(r['risks']) or 'none recorded'}."]
    svc=r.get("services") or {};res=r.get("ai_research") or {}
    if svc or res:
        lines+=["","## Robot",""]
        if svc:lines.append(f"- Engine `{svc.get('engine')}` · last bar {svc.get('last_bar_ts')} · halt: {svc.get('halt') or 'none'} · kill: {svc.get('kill')}")
        if res:
            news=res.get("news");sel=res.get("selection") or {}
            lines.append(f"- Selection: {', '.join(f'{k} -> {x}' for k,x in sel.items()) or 'none (cash)'} · learning runs {res.get('learning_runs')} · proposal pending: {res.get('pending_proposal')}")
            if news is not None:lines.append(f"- News: {news if isinstance(news,str) else news.get('status', news)}")
    if r["missing"]:
        lines+=["","## Missing data (not zero)",""]+[f"- `{m['field']}`: {m['reason']}" for m in r["missing"]]
    return "\n".join(lines)+"\n"
