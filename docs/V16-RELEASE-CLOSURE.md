# SKLUBS QUANT OS — remaining six acceptance gates

Branch v16/release-consolidation extends V16 8a98a3763a1eb7f34c7e896528d1568c58521576. No real feed, real orders, VPS changes, independent signoff or main merge. The goal is a single reviewed private synthetic candidate and a separate authorized external-paper path.

| Gate | Implementation / evidence | Remaining condition |
|---|---|---|
| Continuous acquisition | market_v16.segments and collector; logical epoch independent of file rotation; first CI 47843333922: 64,802 synthetic events, 64 immutable segments, 9h virtual, 2,054.62 events/s archive benchmark; five tests incl actual local socket rotation and recovery | Actual supplier rights; measured live throughput, disk, clock, reconnect gaps and continuous 8h context. |
| Real-time paper | V16 synthetic incremental tail/consumer prototype, V9/V11/V13 signals; verify exact-head incremental and restart benchmark. V15 original private persistent runner remains intact. | Separate authorized real input driver, wall-clock stale watchdog, live per-channel reconciliation, market metadata and independent validation. No real source accepted by tail. |
| Endurance 24h / 7d | scripts/soak_v16.py records actual elapsed monotonic time and every sample; 24h/7d command, no accelerated time. Existing V16 180s CI soak + exact restore passed. | Run on target server for actual duration, including representative authorized data load separately; completed synthetic replay is mostly service-idle endurance, not a 7-day trading test. |
| Private Coolify | Existing compose.v16.yaml, named volumes, loopback terminal, isolated paper. Read-only target preflight and operator guide. | Actual target access, validated generated Compose, private networking, credentials, backup/restore, measured resource headroom. |
| Independent audit | Internal review and evidence register, strict native HFT quarantine and new reviewer handoff. | Qualified separate reviewer, no self-certification. |
| Main consolidation | Complete draft PR directly against main, not a partial chain merge. Preserve red native HFT and test evidence. | Owner review, exact-head CI and security approval; no automatic merge. |

## Storage and capture protocol

One directory is one connection epoch; source/symbol/session/local seq never change across physical segments. 1024 rows or 8MiB logical per segment, bounded pending WAL (4096 rows,32MiB), max 5,000,000 events / 20,000 segments per epoch and operator disk quota 1–64GiB (default 8), free reserve 512MiB. SQLite FULL WAL; physical Parquet hash and logical hash, chained manifests, atomic rename/fsync before catalog transaction; delete pending rows only after catalog commit. Recovery adopts an exact published tail that matches the WAL or refuses. If connection dies, mark epoch interrupted without inventing a provider event and choose a new directory for the next connection. No stitching across reconnects; no automatic unattended reconnect manager yet. No real source or cross-market continuous test. The pilot has an explicit per-epoch quota, not an unlimited warehouse; the 5M cap at 1,000/s is only ~83 minutes. Scale segmentation/catalog limits after measured workload and independent review. Capture one symbol per invocation, up to 12h overall or event/disk quota. It writes accepted provider frames synchronously; high-rate backpressure and durable batch tuning still need measurement. Local sequence and CRC cannot prove exchange completeness.

Operator synthetic test (new directories):
    python -m pip install -r requirements-market-v8.lock
    python -m market_v16 --root history/closure-epoch demo
    python -m market_v16 --root history/closure-epoch verify
    python -m market_v16 --root history/closure-epoch paper-demo
    python -m market_v16 --root history/closure-epoch tail-demo --state history/closure-tail-state

The tail consumer reads only indexed, fsynced immutable chunks, not pending rows, via read-only SQLite connection. Verify chain/identity and process causal events. Atomic SQLite cursor, wallet and ledger; restart reconstructs feature prefix from verified segments. On gap, latch fault and preserve unresolved exposure; no new entry. Consumer has no real-time stale watchdog in this prototype, no cross-market synchronization or automatic background service. It accepts synthetic BTC only and does not change the V15 runtime source fence. Tail-demo drains currently committed segments then exits; invoke again with same state to advance. No external market or broker orders. Keep raw data private.

Acquisition CLI is separate, not wired to the wallet; requires V8 permission gate plus reviewed SKLUBS_V16_CAPTURE_PERMISSION, host clock review and explicit --confirm-authorized. Obtain genuine rights before use, not merely set env flags. Capture into NEW directory, on interruption recover old directory before starting a fresh one. Verify actual provider timestamps/semantics and throughput. No live acquisition performed. See V16-DATA-CAPACITY.md. A physical archive can pass local integrity yet be incomplete at the exchange; verify source quality independently.

## Target preflight and endurance

Use scripts/target_preflight_v16.py on the actual Linux target as a read-only diagnostic; it does not deploy or alter NTP. Review available RAM, disk, local Docker and host NTP status, independently verify clock offsets and generated Coolify definition. Fresh private stack via compose.v16.yaml, no domains, no real capture service. See V16-PRIVATE-STAGING.md.

After target pilot starts and health/worker/monitor are fresh, run from a separate protected terminal:
    python3 -m scripts.soak_v16 --duration 24h --interval 30 --output reports/v16-24h.jsonl --confirm-synthetic
    python3 -m scripts.soak_v16 --duration 7d --interval 30 --output reports/v16-7d.jsonl --confirm-synthetic

For Coolify, provide only the terminal password through a separate owner-only file with --password-file; do not put credentials in the command, Git or report. Output is exclusive-create, mode 0600. It records running/completed sample counts, cursor and revision monotonicity, health/role/fences, max report age, sample gaps and real elapsed time. Each sample fsyncs, final record binds hash of sample lines. Interrupted run is NOT a passed test. Do not edit or reuse old output. Run in an operator-managed long-lived session; no promise of asynchronous execution by chat. Additional CPU/RSS/disk, restart, backup and representative active load measurements required. No financial readiness claim.

## HFT and review evidence
Run 47840389463: patched passive position, balance and fees passed; partial then cancel passed; native multi-level IOC 2.5 requested vs .5 accounted, balance -50.03 instead of -250.12. Keep isolated; no patch promoted. Original V13 native 2.4.4 regression remains visible. V16 staging run 47841121040 passed 180.59s, 37 samples and 66-file restore; browser navigation failed on Strategy Marketplace after switching from a different result shape. The closure branch scopes module response state by tab/dataset and requires new Chromium run. No claim final full CI until evidence.

Before releasing, use docs/V16-INDEPENDENT-REVIEW.md; record exact branch/commit and all unresolved findings. No merge or actual deployment without approved gate decisions.
