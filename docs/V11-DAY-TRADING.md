# V11 — Day Trading Engine

## Scope and baseline

Research only, offline. V10 commit 18739a0c92a2dcad50cb1d45ee1d8e4fb255de93 passed all five push workflows, including HftBacktest BBO compatibility and Chromium. V11 preserves V8–V10, F01–F09 and all prior authorization gates. No exchange keys, live orders, feed activation, new execution route, deployment or merge to main.

## Causal multi-timeframe features

Reconstruct observed OHLCV bars from trades grouped by UTC receipt time, not exchange event time. Windows: 1m, 5m, 15m, 30m, 1h, 4h. Close previous observed window only when an event arrives in the next adjacent bucket. Missing/silent trade observations (>3 seconds) reset warmup, no invented data. Require respectively 6,3,2,2,2,2 closed contiguous bars before day decisions. Exclude open final buckets; context is not a guarantee of exchange completeness. No future prices used as features. Invalid/incomplete archives excluded retrospectively. V9 scanner and V10 observed L2 reconstruction reused; raw archives must pass V8 physical/logical hashes.

Three fixed, uncalibrated research hypotheses: trend continuation (5m/15m uptrend, positive 1h/4h context and positive last minute near recent range high), range reversion (range context, positive last minute in lower region of prior range), reversal research (negative recent 5m change with positive last-minute reaction). Exact rules in market_v11/features.py. These are engineering fixtures, not investment recommendations. One decision opportunity per closed 1m bar with sufficient history. Longer timeframes supply context; no predictive accuracy implied. V9 scalping candidates are separate baseline.

## Fair comparison and virtual accounting

Four independent, sequential virtual portfolios per market: scalp_v9, trend_continuation, range_reversion, reversal_research. Common per-market interval starts at first fully warmed minute (typically after 8h) and ends at capture end. Initial 10000 virtual quote units, 10% entry budget capped by cash, one position and one pending action, no leverage/shorting. Shared 250ms assumed latency, 10bp fee per leg, 5bp adverse slippage, 25% of observed displayed liquidity, 1500ms additional wait. These are not measured venue conditions. V10's L2 sweep is reused, not HftBacktest fill/queue execution. No resting orders. Signal cannot fill at its own timestamp; require later timestamped book observation at/after decision+delay. Reject wide entry spread (>20bp), stale or invalid quote and expired entry. No fabricated liquidation. One exit sweep; residual exposure after partial exit or unavailable execution is unresolved and blocks new entries. Quotes silent >3s with pending action/position cause halt and prevent further simulated executions. No automatic gap recovery.

Holding limits: scalp 5s, trend/reversal 15m, range 10m. Exit requested after observing elapsed hold, marked position loss >=0.7% or gain >=1%, risk halt, or UTC-day cutoff. These thresholds are experimental. A later quote is required to fill an exit; no guaranteed maximum duration or loss. No new entry near UTC cutoff; unresolved position may remain across day boundary. Risk drawdown >=5% or marked exposure >15% latches new entries, permits one modeled risk exit if valid market observation is available. Different from F07 emergency stop; isolated offline research only. Mark equity to latest valid bid (not executable liquidation value); include fees and realized/unrealized P&L with Decimal accounting. Capture end with open position preserves marked exposure, does not invent an exit. Drawdown sampled at quote observations, not intrainterval. Do not combine independent portfolios' returns, infer execution capacity or claim profitability. Raw historical venue timestamps and measured latency, depth dynamics, tick/lot and exchange restrictions are still needed. No tuning on evaluation data.

## Local research and dashboard

Python 3.12 isolated V8 environment with requirements-market-v8.lock. No HFT dependency needed for V11.
    mkdir -p history/day-trading-v11
    chmod 755 history/day-trading-v11
    python -m market_v11 demo
    python -m market_v11 scan SESSION_UUID_1 SESSION_UUID_2
    python -m market_v11 verify RUN_ID
Demo creates separate fictional archives (9h, 2s cadence, 32402 events per market), not actual prices. Same capture for all four strategies; 8h warmup and approximately 1h comparison. Early short captures explicitly refuse comparison. Original V8 size limits remain. For actual archive research require verified provider rights, SKLUBS_V11_RESEARCH_PERMISSION_KRAKEN and --confirm-authorized, without network calls. Authorization is a declaration, not legal verification. No real-data transfer to AI.

Reuse immutable V9 journal, deterministic run identity, manifest hashes and bounded storage. Latest.json read-only via existing authenticated /api/day-v11/status. Private journal includes every action/refusal; UI exposes bounded excerpt, per-market strategy table, capital chart, six timeframes, marked and realized P&L, and unresolved state. Signal Graphite colors retained in existing terminal; separate full design kit integration not performed. No public activation route.

## Validation and release

Run V11 unit and archive tests, nine-hour synthetic comparison, Chromium desktop/mobile, V8–V10 regression and existing Paper engine/Docker. Report actual results at exact head. HFT compatibility is not fill parity. No cloud soak, user-machine installation, authorized tick/L2 acquisition or actual agent runtime test. V12 should coordinate bots with shared virtual capital and independent risk, not sum V11 independent portfolios. F10 secure private cloud and V15 authorized feed still require separate review. No live trading.
