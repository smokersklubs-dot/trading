# V16 — consolidation audit and release decision (2026-12-07)

## Scope
Baseline v15/realtime-paper 25d00edb3a7c50e8f592071c938d7971fe369b9a: 279 tracked files, 18 workflow definitions, full stacked work since V1/F09. Reviewed exact Git tree, previous test evidence and key contracts for capture, V9/V11 decisions, V13 execution, V12/V15 persistence, agent protocol, API auth, roles, Docker and frontend. This is an engineering consolidation review, not an exhaustive independent code/security/financial audit. No source on main merged; repository visibility observed PUBLIC at baseline. Do not change visibility or deploy without explicit owner approval.

## Findings and action register
| ID | Priority | Finding | V16 action / residual gate |
|---|---|---|---|
| A01 | P0 | HFT native 2.4.4 drops partial fill accounting; upstream issue #316; #323 still open | Confirmed source cause; isolated patch and tests. Native HFT excluded from runtime, original red regression retained. Known broader taker/IOC and reject/modify concerns. Independent parity before adoption. |
| A02 | P0 | No evidence of actual provider permission | V16 read-only release gate blocks; see rights checklist. Env flag cannot constitute legal consent. |
| A03 | P0 | V15 max 45k events/session and 4GiB pilot quota cannot guarantee 8h market context | Capacity calculator and concrete storage architecture plan. No fake continuity or automatic stitching. |
| A04 | P0 | V15 runner consumes only one fictional BTC archive, not external live stream | Preserve source check and isolated network. External adapter, continuity/reconciliation and real observation soak remain required. |
| A05 | P0 | No validated profitable strategy, V14 both folds rejected, fixture already exposed | No promotion or parameter changes. Fresh locked data and independent statistical/execution review. |
| A06 | P0 | Repository public; main incomplete | Branch V16 draft PR; protect repo and consolidate with human approval, never merge partial stacked history blindly. |
| A07 | P1 | HFT candidate unreviewed and native dependency chain complex | Separate research workflow only, immutable upstream revision, no HFT/Optuna in runtime images. |
| A08 | P1 | V15 transient in-memory state may advance on aborted DB transaction if caller catches exception | Poison runner after commit failure; close/reopen verified committed cursor before retry. |
| A09 | P1 | Private state lacked complete backup/restore routine | Stopped-runner snapshot with lock, inventory and hash; new isolated restore path; CI exact report/ledger/manifest comparison. No offsite encrypted backup or target restore verified. |
| A10 | P1 | Existing Compose overlays/manual mount ownership inconvenient for Coolify | Single compose.v16.yaml with dedicated named volumes, one-shot report permissions, no network on paper, loopback terminal, static and actual runtime checks. Server not tested. |
| A11 | P1 | Basic auth local-only, proxy/rate-limit assumptions, no reviewed remote identity | Do not expose public domains; SSH/VPN private access. Validate rendered Coolify network, auth, TLS/SSO/MFA if later applicable; independent pentest and rotation. |
| A12 | P1 | Docker base tags and some transitive dependency resolution not immutable/hashes | Dependency audits and package pins; lock image digests, SBOM, signed artifacts, review upstream action pins before actual release. |
| A13 | P1 | Agents configured only, proposals not real model executions | Preserve F09 isolated synthetic probe protocol; no runtime/secret access or agent self-approval. |
| A14 | P1 | 250ms/1s latency assumptions not measured venue times; L2 replay ignores market impact | Preserve explicit caveats, calibrate using permitted data, venue metadata and independent reference. |
| A15 | P1 | 9h virtual replay is not 9h wall-clock endurance | V16 180s disposable CI soak plus V15 SIGKILL tests; actual VPS 24h and 7-day pilot, capacity/fault drill pending. |
| A16 | P2 | Original Signal Graphite 20-route mockup not fully ported | Shared exact tokens, landing and 17 grouped existing module views plus release gate; original design kit retained separately, remaining pixel/route/artistic and accessibility review. |
| A17 | P1 | Runtime status reports local summaries, hashes not signatures, administrator can alter state | Trusted local boundary only; separate ACLs, backup integrity, evidence chain and independent audit before deployment. |
| A18 | P1 | Synthetic paper strategies need long uninterrupted warmup; expiry/partial exits can leave open exposure | Preserve all unresolved states, no automatic liquidation or data recovery across uncertain gaps. |

## Release decision
No-go for public production, external feed activation, real trading, autonomous financial promotion, or declaring the whole project finished. Conditional candidate for a fresh private synthetic staging stack after exact-commit CI review. Actual VPS and provider authorization are operator-owned gates. Do not hide V13 or candidate native failures in the CI results.

## Measured initial V16 staging evidence
Run 47839646435 (code commit c145565c07c78af259950fe6c37e0b82d77b8128): dependency audits passed; 180.46s wall-clock soak, 37 samples, maximum published report age .62s, no native HFT package in runtime, paper network none, 32,402 events completed, exact restore of 66 files / 14,472,995 bytes to a disposable volume, identical state and 53 journal rows. Browser step failed on ambiguous .sg-hero h2 locator (login heading also matched); narrowed to .sg-hero-copy h2. Do not claim V16 browser or complete workflow passed until retested. F02/F04 legacy browser workflow 47839646322 passed. Main Python 168 tests passed at dcf3fd4 (47840243553). This does not certify target VPS.
