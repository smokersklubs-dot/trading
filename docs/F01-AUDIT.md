# F01 — Source audit and consolidation (2026-12-06)
Scope: repository metadata, full V7 Git tree and PR metadata, existing CI evidence, targeted source review of simulation, HTTP/API, queue, data, paper replay, frontend/infra. This is not a full external security audit, browser review, dependency CVE scan or proof of financial validity.
## Verified baseline
Repository public; default main; main has only CLAUDE.md and prototype/index.html. V7 head 07b183503ae16894c4095428f571984a24d5685a contains 71 tracked files, Git tree not truncated. Six draft PRs open and reported mergeable, no merge yet. V7 CI: paper engine 47692202317 success (45 tests), historical 47692202154 success, Docker integration 47692202275 success.
## Findings and disposition
| ID | Priority | Finding | F01 disposition |
|---|---|---|---|
| F01-01 | P0 | Public repository despite private-pilot objective | Owner to approve visibility change; no change made; previous copies cannot be recalled |
| F01-02 | P0 | Main incomplete; stacked PRs 1–6 | Audit branch based on V7; merge plan below, no merge |
| F01-03 | P0 | HTTP body limit checked only Content-Length | Added actual-byte ASGI guard + regression tests; still need proxy timeouts and rate limits |
| F01-04 | P0 | Public feeds enabled without explicit permission; V4 CLI can send external data to model | Provider-specific permission gate; external AI data gate; declarations do not establish legal rights |
| F01-05 | P0 | Invalid OHLC candle did not latch simulation halt | Fail closed and clear pending signal; regression test |
| F01-06 | P0 | No reproducible dependency lockfiles, image digests, SBOM, vulnerability and license report | Block release; generate in clean environment, audit and pin |
| F01-07 | P0 | Basic auth single operator, no MFA/RBAC, TLS/proxy limits, production secrets rotation or DB least-privilege | Keep local/private; harden and test before external exposure |
| F01-08 | P0 | No verified live feed, persistent live paper ledger, or realistic fill timing | Historical replay remains clearly labelled; next-open fill is a historical assumption, not attainable after receiving a closed candle; implement executable timing and durable state before live paper |
| F01-09 | P0 | One historical OHLC source, no volume, no independent multi-asset dataset; negative baseline | Acquire licensed OHLCV; no invented volume; validate independently, freeze holdout |
| F01-10 | P0 | AI model not tested; supervisor CLI only | Test local model and schema, bounded privileges, operator approval |
| F01-11 | P1 | Queue 20-minute lease not hard timeout, no heartbeat; queued-only cancel; no retry | Add supervised process deadlines, heartbeat, recovery, quotas |
| F01-12 | P1 | Float accounting, entry exposure can drift, drawdown sampled open/close only; stop not loss guarantee | Decimal ledger, exposure policies, liquidity and intrabar uncertainty tests |
| F01-13 | P1 | Walk-forward selects within each train window; no final untouched holdout or multiple-testing control; unbalanced benchmarks | Pre-register hypotheses, nested chronological validation, comparable costs/exposure and uncertainty |
| F01-14 | P1 | Browser E2E/mobile/accessibility not verified; paper replay batch preloads future frames; builder supports flat AND/OR only | Add E2E and honest blind replay; UI review |
| F01-15 | P1 | Backup script not exercised; no restore/DR test | Test on disposable database, never delete live volumes |
| F01-16 | P1 | Backup/secrets patterns missing from default build context/git excludes | Expanded ignore patterns; historical secrets require dedicated scan and rotation |
| F01-17 | P1 | Local data manifests assert provenance without proof; no complete provider registry | Require verified authorization record and file integrity, review all ingestion |
| F01-18 | P1 | Coolify not deployed; no staging URL | Private staging only after approval and prior gates |
## F01 behavior changes
Public adapters refuse before network or CCXT import unless SKLUBS_MARKET_DATA_PERMISSION_KRAKEN or SKLUBS_MARKET_DATA_PERMISSION_COINBASE contains a verified operator reference for permitted research. Do not set these merely to bypass the gate; public data is not automatically licensed for algorithmic use. For quant_v4.py --model with --csv or --public also require SKLUBS_AI_DATA_PERMISSION after verifying separate model-use rights. Synthetic examples unaffected. Keep actual contracts/credentials out of Git; references are declarations, not legal verification. Historical pinned Maketo reproduction unaffected.
HTTP guard caps actual body at 32768 bytes including chunked requests, rejects invalid lengths; it is not comprehensive DDoS protection. Risk stream halts on invalid OHLCV, clears pending signals on malformed/stale/gap/duplicate. Existing historical baseline unchanged.
## F02 merge plan
Review actual diffs and tests on final commit. Prefer merge commits preserving ancestry, or one reviewed consolidated PR from F01 to main; do not blindly squash/rebase each stacked PR. PRs 1–6 target main -> V2 -> V3 -> V4 -> V5 -> V6 -> V7, F01 targets V7. Keep branches as rollback refs. No merge, force push, branch deletion, visibility change or deployment performed during F01.
## Release
F01 is an audit and partial remediation, not product completion. Before F02 review changes, verify CI at final head, confirm owner privacy choice, run clean build, dependency audits, E2E and data/security gates in docs/HANDOFF.md. Use private paper research only. No live execution.
