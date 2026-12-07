"""Synthetic-only segmented paper acceptance, actual V9/V11/V13 signals.
Offline, incremental archive read. Not an external stream or persistent runner.
"""
import hashlib
from decimal import Decimal as D,localcontext
from market_v8.events import canonical,Envelope,NS
from market_v9.scanner import Scanner
from market_v11.fixtures import scenario
from market_v13.engine import Replay
from market_v15.stream import Signals,process,PROFILE
from quant_studio.multi_bot_v12 import reserved,exposure
from .segments import MAX_EVENTS

def dense_fixture():
    # 9h, 1s observed quotes/trades, >50k total events. Same fictional price path.
    original=scenario("BTC/USD");env=Envelope("synthetic_fixture","BTC/USD")
    yield env.make("start",original[0]["recv_ns"],{"reason":"connected"})
    for i in range(1,len(original)-1,2):
        book,trade=original[i:i+2]
        assert book["kind"].startswith("book_") and trade["kind"]=="trade"
        for offset in (0,NS):
            p=book["payload"] if not offset else {"bids":[],"asks":[],"checksum":book["payload"]["checksum"]}
            yield env.make(book["kind"] if not offset else "book_update",book["recv_ns"]+offset,p,book["event_ns"]+offset)
            payload=trade["payload"]|{"trade_id":trade["payload"]["trade_id"]*2+int(bool(offset))}
            yield env.make("trade",trade["recv_ns"]+offset,payload,trade["event_ns"]+offset)
    yield env.make("end",original[-1]["recv_ns"],{"reason":"completed"})

def replay(epoch):
    m=epoch.meta()
    if not m or m["phase"]!="closed" or m["source"]!="synthetic_fixture" or m["symbol"]!="BTC/USD":
        raise ValueError("Closed synthetic BTC epoch only; external paper adapter is not approved")
    r=Replay(["BTC/USD"],PROFILE);s=Signals();s.scanner=Scanner(max_events=MAX_EVENTS)
    journal=hashlib.sha256();count=0;first=last=None;rows=0
    with localcontext() as ctx:
        ctx.prec=50
        for e in epoch.iter_verified():
            if first is None:first=e["recv_ns"]
            last=e["recv_ns"];count+=1
            process(r,s,e)
            for x in r.rows:
                journal.update(canonical(x)+b"\n");rows+=1
            r.rows.clear();r.curve.clear()
            if len(r.latencies)>100:del r.latencies[:-100]
        if not s.scanner.clean_end:raise ValueError("No complete validated observation epoch")
        return {"mode":"segmented_synthetic_paper_replay","source":"synthetic_fixture","session":m["session"],
            "events":count,"segments":m["chunks"],"chain":m["chain"],"virtual_hours":(last-first)/NS/3600,
            "warmup_ready":s.ready,"closed_bars":s.context()["closed_bars"],"computed_signals":r.stats["strategy_signal"],
            "buy_fills":r.stats["buy_fill"],"sell_fills":r.stats["sell_fill"],"equity":r.s["equity"],
            "reserved":str(reserved(r.s)),"exposure":str(exposure(r.s)),"journal_rows":rows,"ledger_sha256":journal.hexdigest(),
            "live_orders":False,"live_connected":False,"promotion_allowed":False,
            "note":"Incremental verified archived replay only, not a live input driver or a persistent multi-market wallet."}
