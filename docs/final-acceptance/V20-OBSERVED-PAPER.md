# V20 — incremental observation-driven paper pilot

Follow-up to V20-PERSISTENT-PAPER.md. Reuses the V20 rule catalog and the conservative experimental portfolio limits. Adds a separate incremental synthetic-only event driver; neither replaces V15/V16 nor changes external source authorization. This pilot contains no network, exchange credentials, real order route or actual market data. All evidence is fictional. No live or 24/7 claim.

## Run locally
Python 3.12, standard library. Choose a new private directory outside the checkout.
    mkdir -m 700 "$HOME/sklubs-observed-paper"
    python -m market_v20.paper_stream --db "$HOME/sklubs-observed-paper/demo.db" --steps 133 demo
    python -m market_v20.paper_stream --db "$HOME/sklubs-observed-paper/demo.db" --steps 300 demo
    python -m market_v20.paper_stream --db "$HOME/sklubs-observed-paper/demo.db" verify
    python -m unittest discover -s tests_v20 -v

Demo: 150 fictional minutes and 300 observations (closed aligned BTC/ETH candles and later bid/ask snapshots), two fixed example policies. Up to 10 registered groups supported, no claim of strategy qualification. The second invocation resumes and the verify command checks the observation/output hash chain and checkpoint. Exact duplicate inputs are ignored; conflicting duplicates, gaps, stale quotes, malformed events or unauthorized source labels latch a persistent fault. Open positions stay unresolved at their last mark, never fabricated exits. All valid events and their outputs commit atomically with the checkpoint; no same-event order at a historical candle's open.

## Event and execution contract
An envelope is {source:"synthetic_fixture", seq, observed_s, kind, payload}. Aligned closed bars must arrive within 30 seconds of their close; quotes contain bid, ask and each displayed quantity. Heartbeat or halt carries an empty payload. The clock is a strictly increasing synthetic observation time in seconds, not host wall time. A rule is calculated only after the closed bar; a marketable paper intent can execute only on a quote observed >=1 second later and within 30 seconds, except risk exits persist. One quote's visible depth is consumed across bots; insufficient quantity refuses the entire order (no partial fill model). Buy at ask plus assumed slippage, sell at bid minus slippage, explicit fees, long/cash only, conservative bid marks. No venue queue, latency distribution, matching or actual execution proof. A missing/stale observation fails closed; no fabricated marks. Halt queues exits, executed only on a later admissible quote. The demo CLI uses an embedded fixture; the Stream.consume interface is for bounded controlled tests only, not a public feed.

One private SQLite DB per fixed config, at most 20,000 accepted observations, WAL FULL, atomic state/journal, SHA-based consistency check, no cryptographic authentication against a malicious local owner. No unbounded scheduler. Daily marks are partial observed windows (not a certified full day), ranking is descriptive P&L per bot, no return inference. Faulted marks are explicitly stale. The cash, positions and realized/unrealized P&L are reconciled on quote marks. Stop thresholds are experimental, not guarantees; gaps can exceed them. Independent accounting/security review remains required.

## Next gates
Build separately approved read-only market adapter and exact source permissions, observed exchange timestamp/sequence reconciliation, real wall-clock watchdog, async quotes per asset and measured latency/depth. Do not remove the synthetic-only admission to connect real feeds. Validate source and strategy rights before any historical or streaming campaign, use private local storage, no Kraken contact now. Integrate qualified strategies into a reviewed paper-only runtime and provide authenticated read-only cockpit/controls, scheduled reporting, retention, backups/restoration, actual local/VPS deployment, 24h/7d endurance and independent review. RD-Agent not installed. No real capital or main merge authorized.
