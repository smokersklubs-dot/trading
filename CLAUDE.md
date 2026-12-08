# REFERENCE BRANCH: `main`
`main` is the single reference branch (consolidated V20, PR #33, merge `a15a4b5`, 2026-12-08). One robot: `trader/` (single paper runtime, synthetic bid/ask in `trader/execution.py`); `market_v20/paper_runtime.py`, `paper_stream.py` and `paper_service.py` are opt-in test references only. All other branches (`v*/**`, `f0*/**`, `final/**`, `fix/trader-unified-paper`) are historical references: never check them out as a base. Start new work on a short-lived branch from `main` and return through a reviewed PR. Read docs/final-acceptance/CONSOLIDATION-REPORT.md, FINAL-STATUS.md and BUG-REGISTRY.md first. No V21. No real money, real orders, leverage, Kraken contact, secrets in Git, data activation, deployment or merge without explicit owner approval. HFT stays quarantined (BUG-005; its workflow is separate and non-blocking).

# SKLUBS QUANT OS — V20 finalization mandate

**Historical handoff source: `v20/claude-handoff` (now contained in `main`).** Do not switch to a historical V16 or earlier branch merely because an old document says to. Read [docs/final-acceptance/HANDOFF.md](docs/final-acceptance/HANDOFF.md), [BASELINE-STATUS.md](docs/final-acceptance/BASELINE-STATUS.md), [AGENTS.md](AGENTS.md), then the V20, V19, V18 and V16 release/independent review docs.

Product priority: read [AUTONOMOUS-TRADER-SPEC.md](docs/final-acceptance/AUTONOMOUS-TRADER-SPEC.md). The target is an end-to-end autonomous paper trader, not just dashboards or signal generation; it gives concrete P0/P1/P2 gaps and acceptance evidence. Keep real-money trading out of scope.

The owner wants Claude Code to finish the existing project, not restart it or create an unrelated V21. Establish exact head of `main`, clean status and a separate short-lived working branch. Audit, correct, test and report evidence. Preserve all prior risk, security, provider rights, synthetic-only runtime and HFT quarantine gates. Actual installation, deployment and real-data research remain pending unless proven. Never enable live orders or leverage, contact Kraken, acquire new paid subscriptions, disclose private data, merge main, deploy remotely or auto-promote a strategy without the applicable separate approval. No real money is authorized. The target is private paper research with EUR 10,000 virtual capital, not a profit guarantee.

Follow .claude/skills/quant-validation, production-release and ai-research where relevant. Development agents may change code in the designated checkout; runtime research/proposal roles remain separately isolated and read-only with no credentials, wallet controls, raw restricted data, holdout outcomes or host Docker socket. Do not treat instructions alone as sandbox enforcement.

Earlier instructions are retained as [historical Claude notes](docs/archive/PRE-HANDOFF-CLAUDE.md); their branch selection is superseded, their safeguards remain binding.

## Local deployment and evidence
Read docs/final-acceptance/V20-TARGET-ACCEPTANCE.md for the dedicated V20 installer, metadata-only data probe, and actual wall-clock endurance commands. Never infer target installation or real-data qualification from CI. No Kraken message, no real capital, no remote deployment without separate review.
