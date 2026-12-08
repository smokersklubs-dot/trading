"""Validated session configuration. Every limit is explicit and stored with the session."""
from market_v20.data import INTERVALS

DEFAULTS={
 "initial_eur":"10000",
 "fee_bps":None,            # required for reviewed data; synthetic defaults to 10
 "slippage_bps":None,       # required for reviewed data; synthetic defaults to 5
 "cost_reference":None,
 "slot_fraction":"0.05",    # entry budget per (bot, symbol) as a share of equity (10 bots x 2 symbols)
 "max_exposure":"0.60",     # total marked exposure / equity
 "symbol_cap":"0.30",       # marked exposure per symbol / equity (owner LIMITS, market_v20.paper_runtime)
 "drawdown_halt":"0.10",    # global, latched; exits at next open (not a guaranteed stop price)
 "daily_loss_limit":"0.03", # entries refused for the rest of the UTC day
 "bot_loss_limit":"0.02",   # bot cumulative realized loss / initial -> bot disabled (human reactivation)
 "max_consecutive_losses":3,# drift detection -> bot disabled (owner LIMITS: quarantine after 3)
 "vol_spike_ratio":"2.5",   # recent/baseline realised volatility above this -> no new entry
 "correlation_threshold":"0.80", # BTC/ETH return correlation at or above this -> combined cap below
 "correlated_exposure_cap":"0.45",
 "regime_filter":True,      # refuse entries in a regime where the variant lost in-sample
 "regime_min_bars":30,
 "warmup_days":120,         # history used for the initial selection, never traded
 "learning_window_days":180,
 "learning_every_days":30,
 "learning_mode":"propose", # "propose": operator approves; "auto_paper": applied in paper only, journaled
 "min_dev_orders":20,
 "news_block_hours":24,
 "news_block_topics":["security_incident","market_disruption"],
 "fill_model":"bar_open",   # "bar_open": fill at next bar open; "quote": fill on a later observed bid/ask with depth
 "max_quote_age_s":120,     # quote must be observed within this many seconds after the decision
}
FILL_MODELS=("bar_open","quote")
LEARNING_MODES=("propose","auto_paper")

def build(source,interval_min,overrides=None):
    c={**DEFAULTS,**(overrides or {})}
    unknown=set(c)-set(DEFAULTS)
    if unknown:raise ValueError("Unknown settings: "+", ".join(sorted(unknown)))
    if interval_min not in INTERVALS:raise ValueError("Interval")
    if source=="synthetic_fixture":
        c["fee_bps"]=10 if c["fee_bps"] is None else c["fee_bps"]
        c["slippage_bps"]=5 if c["slippage_bps"] is None else c["slippage_bps"]
        c["cost_reference"]=c["cost_reference"] or "synthetic test assumptions"
    for k in ("fee_bps","slippage_bps"):
        if type(c[k]) is not int or not 0<=c[k]<=200:raise ValueError("Explicit fee/slippage bps required (0-200)")
    if not isinstance(c["cost_reference"],str) or not 1<=len(c["cost_reference"].strip())<=300:
        raise ValueError("Cost reference (evidence or stated assumption) required")
    for k,lo,hi in (("slot_fraction","0.001","0.25"),("max_exposure","0.01","1"),("symbol_cap","0.01","1"),
                    ("drawdown_halt","0.01","0.5"),("daily_loss_limit","0.001","0.5"),("bot_loss_limit","0.001","0.5")):
        from decimal import Decimal as D
        v=D(str(c[k]))
        if not D(lo)<=v<=D(hi):raise ValueError(f"{k} out of range")
        c[k]=str(v)
    if str(c["initial_eur"])!="10000":raise ValueError("Fictional capital is fixed at 10000 EUR")
    for k,lo,hi in (("max_consecutive_losses",2,50),("warmup_days",60,3650),("learning_window_days",60,3650),
                    ("learning_every_days",1,365),("min_dev_orders",1,1000),("news_block_hours",0,720)):
        if type(c[k]) is not int or not lo<=c[k]<=hi:raise ValueError(f"{k} out of range")
    if c["learning_mode"] not in LEARNING_MODES:raise ValueError("learning_mode")
    if c["fill_model"] not in FILL_MODELS:raise ValueError("fill_model")
    if type(c["max_quote_age_s"]) is not int or not 1<=c["max_quote_age_s"]<=3600:raise ValueError("max_quote_age_s out of range")
    if not isinstance(c["news_block_topics"],list) or not all(isinstance(x,str) for x in c["news_block_topics"]):raise ValueError("news topics")
    c["interval_min"]=interval_min;c["source"]=source
    return c
