"""Source registry and bounded, explicit local Tardis CSV sample inspection.

Free access is not a data license. No download/client, API key, account route,
auto-promotion or real-time integration. Real CSV inspection needs review of
the exact file's use rights, native units and side semantics.
"""
import csv,gzip,hashlib,io,json,re,datetime as dt
from pathlib import Path
from market_v8.events import decimal_text,NS

CATALOG=[
 {"id":"kraken","name":"Kraken archives / public API","cost":"download/public access; no paid plan selected","state":"rights_review_required","url":"https://support.kraken.com/articles/360047543791-downloadable-historical-market-data-time-and-sales-","note":"Trades; actual archive acquisition not performed; commercial API use may require permission."},
 {"id":"tardis","name":"Tardis first-day samples","cost":"free first day of month, no API key","state":"rights_review_required","url":"https://docs.tardis.dev/downloadable-csv-files/overview","note":"Only local, reviewed samples. Paid plans and API keys excluded."},
 {"id":"binance","name":"Binance Vision","cost":"free download","state":"restricted_not_enabled","url":"https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md","note":"CC BY-NC-SA 4.0 dataset terms v1.0 (2026-08-26). Owner accepted 2026-12-15: private offline backtests only via market_v20/prepare_binance_vision.py (owner-gated, local, no CI download); never live, paper-robot, commercial or redistributed use."},
 {"id":"zenodo-l2","name":"Six-exchange L2 research dataset","cost":"free download, declared CC BY 4.0","state":"provenance_review_required","url":"https://zenodo.org/records/10600374","note":"54.5 MB archive; format, coverage, upstream rights not inspected."},
 {"id":"orderflow","name":"Order Flow Screener","cost":"Apache-2.0 code","state":"reference_only","url":"https://github.com/zadescoxp/order-flow-screener","note":"Analytical ideas only; no third-party SDK/feeds connected."},
 {"id":"river","name":"River","cost":"BSD-3-Clause code","state":"isolated_research","url":"https://github.com/online-ml/river","note":"Local CPU online ML; no AI API."},
 {"id":"nautilus","name":"NautilusTrader","cost":"LGPL-3.0 code","state":"isolated_candidate","url":"https://github.com/nautechsystems/nautilus_trader","note":"V2 RC (2.0.0rc7) requires separate Python >=3.13 environment; native parity not presumed."},
]
BASE=["exchange","symbol","timestamp","local_timestamp"]
TRADE=BASE+["id","side","price","amount"]
BOOK=BASE+[f"{s}[{i}].{v}" for i in range(5) for s in ("asks","bids") for v in ("price","amount")]
DERIV=BASE+["funding_timestamp","funding_rate","predicted_funding_rate","open_interest","last_price","index_price","mark_price"]
HEADERS={"trades":TRADE,"liquidations":TRADE,"book_snapshot_5":BOOK,"derivative_ticker":DERIV}
MAX_FILE=64*1024**2
MAX_ROWS=200_000
MAX_EXPANDED=128*1024**2

def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()
def rights(meta,path):
    keys={"provider","dataset","day","venue","instrument","market","quantity_unit","cost_eur","file_sha256","scope","permission_ref","reviewed"}
    if not isinstance(meta,dict) or set(meta)!=keys or meta["provider"]!="tardis_free_sample" or meta["scope"]!="private_offline_research" or meta["reviewed"] is not True:
        raise ValueError("Exact reviewed research rights record required")
    if type(meta["cost_eur"]) is not int or meta["cost_eur"]!=0:raise ValueError("Paid data prohibited")
    day=dt.date.fromisoformat(meta["day"])
    if day.day!=1 or day>=dt.datetime.now(dt.timezone.utc).date():raise ValueError("Only completed first-day samples")
    if meta["dataset"] not in HEADERS or meta["market"] not in ("spot","perpetual") or meta["quantity_unit"] not in ("base","contract"):
        raise ValueError("Unsupported dataset metadata")
    if meta["dataset"] in ("derivative_ticker","liquidations") and meta["market"]!="perpetual":raise ValueError("Derivative source identity")
    if meta["market"]=="spot" and meta["quantity_unit"]!="base":raise ValueError("Spot native quantity unit")
    for k in ("venue","instrument"):
        if not isinstance(meta[k],str) or not re.fullmatch(r"[A-Za-z0-9._:/-]{1,48}",meta[k]):raise ValueError("Invalid source identity")
    if not isinstance(meta["permission_ref"],str) or not 1<=len(meta["permission_ref"].strip())<=200:raise ValueError("Review reference")
    path=Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size>MAX_FILE:raise ValueError("Local CSV file budget")
    if meta["file_sha256"]!=sha(path):raise ValueError("Source hash mismatch")
    return day

def ns(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]{1,16}",value):raise ValueError("Invalid microseconds")
    n=int(value)*1000
    if n>=2**63:raise ValueError("Timestamp overflow")
    return n

def funding(value):
    if value=="":return None
    if value.startswith("-"):return "-"+decimal_text(value[1:],True)
    return decimal_text(value,True)

def normalize(row,meta,seq):
    if set(row)!=set(HEADERS[meta["dataset"]]) or None in row.values():raise ValueError("CSV shape")
    if row["exchange"]!=meta["venue"] or row["symbol"]!=meta["instrument"]:raise ValueError("File identity changed")
    t,recv=ns(row["timestamp"]),ns(row["local_timestamp"])
    # Preserve the reported event time (may be vendor fallback); no measured RTT claim.
    if not 0<=recv-t<=60*NS:raise ValueError("Skew or stale sample")
    kind=meta["dataset"]
    if kind in ("trades","liquidations"):
        if row["side"] not in ("buy","sell","unknown") or len(row["id"])>128:raise ValueError("Invalid side/id")
        p={"id":row["id"] or None,"side":row["side"],"price":decimal_text(row["price"]),"qty":decimal_text(row["amount"])}
        kind="trade" if kind=="trades" else "liquidation"
    elif kind=="book_snapshot_5":
        p={}
        for side in ("bids","asks"):
            levels=[];missing=False
            for i in range(5):
                price,qty=row[f"{side}[{i}].price"],row[f"{side}[{i}].amount"]
                if not price and not qty:missing=True;continue
                if missing or not price or not qty:raise ValueError("Noncontiguous/partial snapshot")
                levels.append([decimal_text(price),decimal_text(qty)])
            p[side]=levels
        kind="book"
    else:
        p={k:decimal_text(row[k],k=="open_interest") if row[k] else None for k in ("open_interest","last_price","index_price","mark_price")}
        p.update(funding_rate=funding(row["funding_rate"]),predicted_funding_rate=funding(row["predicted_funding_rate"]),funding_ns=ns(row["funding_timestamp"]) if row["funding_timestamp"] else None)
        kind="derivative"
    return {"source":"tardis_sample","venue":meta["venue"],"instrument":meta["instrument"],"market":meta["market"],"unit":meta["quantity_unit"],"kind":kind,"seq":seq,"event_ns":t,"recv_ns":recv,"payload":p}

def read_sample(path,meta):
    day=rights(meta,path);path=Path(path)
    # No multiline CSV fields required by this provider. Bound decompression and every line.
    op=gzip.open if path.suffix==".gz" else open
    total=0
    def lines(f):
        nonlocal total
        while raw:=f.readline(32769):
            total+=len(raw)
            if len(raw)>32768 or total>MAX_EXPANDED:raise ValueError("Expanded sample budget")
            yield raw.decode("utf-8")
    last=-1;seen=set()
    with op(path,"rb") as f:
        reader=csv.DictReader(lines(f),strict=True)
        if reader.fieldnames!=HEADERS[meta["dataset"]]:raise ValueError("Exact CSV header required")
        for i,row in enumerate(reader,1):
            if i>MAX_ROWS:raise ValueError("Local sample row budget")
            if None in row:raise ValueError("Extra CSV fields")
            e=normalize(row,meta,i)
            if e["recv_ns"]<last:raise ValueError("Nonmonotone local arrival time")
            if dt.datetime.fromtimestamp(e["recv_ns"]//NS,dt.timezone.utc).date()!=day:raise ValueError("Outside reviewed sample day")
            last=e["recv_ns"]
            tid=e["payload"].get("id")
            if tid is not None:
                if tid in seen:raise ValueError("Duplicate provider ID; review source")
                seen.add(tid)
            yield e
    if sha(path)!=meta["file_sha256"]:raise ValueError("Source changed during reading")
