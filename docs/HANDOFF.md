# Claude Code — finalization work order
Target: private, reproducible simulation/research pilot with real authorized market data and verified operations. Not public or live execution.
## P0 — release gates (all mandatory)
- [ ] Inspect stacked PRs 1–6, compare actual diffs, ensure full sources in V7, review/merge bottom-up after green CI; never force-push or overwrite user's work.
- [ ] Rebuild from clean clone; lock npm and Python dependencies, pin image digests, generate SBOM/NOTICE, run vulnerability/license audits and resolve critical/high issues; review external data rights.
- [ ] Run unit, Docker integration and pinned historical workflows; add Playwright browser E2E for login, builder, saved rules, queue, replay, logout, mobile; ensure errors are actionable. Verify queue recovery, cancellation, duplicate and concurrent submissions, hard timeout, restart, migrations.
- [ ] Secure operator access with TLS, VPN or private reverse proxy, robust auth/session handling, CSRF, rate/body limits, secret rotation, audit logs, DB least privilege, resource quotas; never store exchange credentials. Document threat model.
- [ ] Acquire at least two independently sourced and authorized OHLCV asset datasets with ≥3 years daily data; confirm rights for algorithmic use and model use separately, gap/duplicate/UTC checks and provenance/checksums. If unavailable, block data gate, do not invent.
- [ ] Validate reference indicators, costs, next-bar fills, drawdown and failure modes; chronological nested walk-forward + frozen untouched holdout, pre-register hypothesis budget, cost/exposure-matched benchmarks and uncertainty. Report losing strategies as-is.
- [ ] Connect a user-approved local Ollama model; schema-only proposals, untrusted input handling, human approval, deterministic checks, no secrets/execution privileges; test bad JSON/timeouts/injection.
- [ ] Implement paper live feed only with authorized read-only data, persisted idempotent session ledger, disconnect/staleness/gap/duplicate and restart tests; no real orders. Distinguish replay from live paper. 
- [ ] Verify backup checksum and restore to a separate disposable DB; protect data/secrets, monitor resource usage, health and queue heartbeat. Document rollback and emergency stop.
- [ ] Deploy private staging on Coolify only with operator approval, no public access by default; run smoke/E2E from actual staging and write release report with evidence, blockers and exact version.
## P1 after P0
Nested strategy graph, scalable queue and workers, streaming charts, full independent multi-asset portfolio, dataset ingestion UI, broader Freqtrade/TA-Lib validation, automated alerts, performance tuning. Defer feature expansion until P0 validated.
## Deliverables
README startup, runbook, architecture and API contracts, test report, reproducible dataset manifests, security/rights audit, rollback, staging URL only when actually verified. Every claim marked implemented/tested/blocked. No profit guarantee, no claim zero bugs. 
