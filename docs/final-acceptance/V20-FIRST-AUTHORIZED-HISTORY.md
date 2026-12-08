# V20 — first authorized historical campaign (local operator only)

Stop accumulating features until data rights and actual results are obtained. The public catalog probe on 2026-12-07 succeeded 10/10 (https://github.com/smokersklubs-dot/trading/actions/runs/47921327420). Binance, OKX, Bybit, Bitget catalog name candidates for BTC/EUR and ETH/EUR were present in trades and books; Kraken candidates were absent. This is discovery, not proof of actual coverage or rights.

## Rights / quality decision
- CryptoHFTData https://www.cryptohftdata.com/terms explicitly allows private company strategy research, but restricts redistribution and downstream reaggregation/embedding. Verify private derived candle creation and upstream rights for the precise provider/venue/period before use.
- Direct Binance Vision archive terms effective 2026-08-26: https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md restrict commercial usage. Do not equate MIT code license with data license. Do not use the third-party source to circumvent any applicable upstream restrictions. A separate supplier grant may exist but has not been verified.
- OKX public API market-data restrictions https://www.okx.com/en-gb/help/okx-api-agreement . Review the actual entity and intended use. No automatic alternative approval.
- https://www.cryptohftdata.com/docs/data-gaps-and-corrections : Bybit spot gap Apr 2026, Bitget spot outage Sep 2026, Binance spot partially missing 2026-09-22 21 UTC, backfill planned. Presence of files is not completeness. The new pilot excludes the documented Binance affected day and refuses every empty hour, wrong pair/unit, duplicate, non-contiguous ID range or missing partition. These conservative checks may reject otherwise usable data; a passing check is not independent exchange completeness certification.
- Technical candidate is Binance spot only, using the documented exact string prices, base quantity, trade_time milliseconds, received_time nanoseconds, https://www.cryptohftdata.com/docs/wire-format-binance-spot . Recheck actual symbols, schema, rights before any download. The implementation uses receipt-time bars, NOT exchange trade-time candles. It refuses delays >60s or clock differences beyond 1s; no synthetic filling. Hourly files are delayed historical files; no claim of low latency live execution.

## Predeclare a campaign
A possible window, NOT an approved source or certified holdout: input 2025-08-01 through 2026-07-31 inclusive, development 2025-10-01 through 2025-12-31, forward 2026-01-01 through 2026-07-31. 61 warmup days, 92 development, 212 forward. 365 input days x 24 hours x 2 pairs = 17,520 files. Anonymous downloader serially waits 2 seconds after each file, lower bound ~9h44 for full archive plus transfer/processing; run first one day, do not download all before quality and capacity checks. No new subscription, no Kraken contact. Keep all raw/derived inputs/reports outside public Git, no raw data to AI.

## First one-day sample after actual authorization
On separate private Linux machine: reviewed Python 3.12, duckdb==1.4.4 (existing V8 lock), reviewed zstd CLI if outer compression. Recheck provider's current no-key limits and source permissions. Create private root mode 0700. Keep genuine permission evidence and exact review JSON outside repository. The CLI requires both a private evidence hash and the approved review JSON hash; these are operator attestations, NOT automated legal verification. Never set the flags simply to get past the gate.

Review JSON fields:
    schema: v20-cryptohft-arrival-review-1
    provider: CryptoHFTData
    venue: binance_spot
    symbols: {"BTC":"BTCEUR","ETH":"ETHEUR"}
    start_day: 2025-08-01
    end_day_exclusive: 2026-08-01
    scope: private_offline_research
    permission_sha256: actual SHA256 of reviewed private evidence
    rights_review_ref: actual reviewer reference
    upstream_rights_reviewed: true ONLY after confirmed
    private_aggregation_permitted: true ONLY after confirmed
    units_reviewed: true ONLY after confirmed
    time_basis: provider_received_time_ns
    cost_eur: 0

Freeze JSON hash with market_v18.alpha.digest. Then execute on operator machine (replace paths and hash):
    python -m market_v20.prepare_cryptohft --review /private/review.json --permission-file /private/permission.txt --approved-id HASH --root /private/hourly-archive --confirm-authorized day --day 2025-08-01

One day 48 files, fixed HTTPS endpoint, no credential/redirect, bounded file/tick size, 30 requests/min maximum nominal, stop on any error or 429 and respect Retry-After before manual retry. Complete day directory is atomically published only on success. Compressed bytes are hashed but raw partitions are not retained by this minimal local converter; keep independently reviewed raw snapshots privately if reproducibility requires exact original data. It is not proof of original exchange completeness. Failed days not published; previous successful days stay intact; completed days cannot be overwritten. Day manifests retain per-object hashes and counts/ID ranges. Measure disk, runtime, missing IDs and delays before proceeding. No use of private outputs in public CI.

After genuine sample review and rights approval, run the exact same command for each remaining predeclared day. No automated resampling/shortening of failed periods to improve results. Independently document quality and coverage in a private file; then assemble hourly or daily:
    python -m market_v20.prepare_cryptohft --review /private/review.json --permission-file /private/permission.txt --approved-id HASH --root /private/hourly-archive --confirm-authorized assemble --interval 1440 --quality-file /private/quality.txt --output /private/daily-input

This produces canonical CSV + review JSON for both symbols only if all fixed days and ID ranges reconcile. The scope is private offline retrospective research; execution proxy is not a measured fill, data rights and quality remain operator-attested. CLI refuses execution when CI or GITHUB_ACTIONS is set. Unit tests use entirely invented records and no HTTP. Before V20 run use the existing plan/run CLI in docs/V20-ALPHA-TOURNAMENT.md; freeze date boundaries, all trial counts, actual venue fee scenario and slippage assumptions, no forward tuning. Choose daily first. If no strategy qualifies, report zero selected. No actual market data, P&L, new paid service, live source, or owner deployment obtained in this change.
