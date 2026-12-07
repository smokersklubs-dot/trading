> **Final acceptance (2026-12-07):** branch `final/acceptance-audit`. Start with [docs/final-acceptance/FINAL-STATUS.md](docs/final-acceptance/FINAL-STATUS.md). Every banner below is historical. Private research and fictional paper trading only; no real money.

> **V17 isolated research branch:** free data/news APIs only; owner permits separately budgeted Claude/ChatGPT/Codex credits. See [V17 budget and news](docs/V17-BUDGET-AND-NEWS.md). No paid AI calls, provider activation, production deployment or main merge. V16 remains the consolidation candidate.

> **Final consolidation candidate:** `v16/release-consolidation`. Read [remaining acceptance gates](docs/V16-RELEASE-CLOSURE.md) and [independent review packet](docs/V16-INDEPENDENT-REVIEW.md). No approved real feed, target deployment or main merge. Synthetic segment-tail pilot only; HFT quarantined.

> **Current acceptance candidate:** `v16/quant-os-acceptance`. Start with [V16 audit](docs/V16-AUDIT.md), [Claude Code handoff](docs/V16-CLAUDE-FINAL-HANDOFF.md), [private staging](docs/V16-PRIVATE-STAGING.md), and [HFT quarantine](docs/V16-HFT-QUARANTINE.md). Synthetic-only. No approved release, real data connection or real orders.

> **Current research candidate:** `v15/realtime-paper`. Read [V15 persistent synthetic paper](docs/V15-REALTIME-PAPER.md) and [private Coolify staging handoff](docs/V15-COOLIFY-HANDOFF.md). Acquisition-only long capture is separately rights-gated; no actual external feed connected. V13 native HFT discrepancy remains open.

> **Current research candidate:** `v14/autonomous-research`. Read [V14 Autonomous Research Lab](docs/V14-AUTONOMOUS-RESEARCH.md). Synthetic-only bounded Optuna experiments, no automated promotion. V13 native HFT accounting discrepancy remains unresolved.

> **Current research candidate:** `v13/execution-simulator`. Read [V13 Execution Simulator Pro](docs/V13-EXECUTION-SIMULATOR.md). Computed offline signals and independent shared-wallet execution profiles only; no live orders or feed.

> **Current research candidate:** `v12/multi-bot-supervisor`. Read [V12 Multi-Bot Supervisor](docs/V12-MULTI-BOT-SUPERVISOR.md). Shared virtual wallet with scripted synthetic intents only. No live feed, autonomous market runner or real orders.

> **Current research candidate:** `v11/day-trading`. Read [V11 Day Trading Engine](docs/V11-DAY-TRADING.md). Offline, independent sequential virtual portfolios only; no live feed or real orders.

> **Current research candidate:** `v10/scalping-research`. Read [V10 Scalping Research Engine](docs/V10-SCALPING-RESEARCH.md). Offline counterfactuals only; no live feed or real orders.

> **Current research candidate:** `v9/opportunity-scanner`. Read [V9 Opportunity Scanner](docs/V9-OPPORTUNITY-SCANNER.md) and V8. Offline research; no execution or live feed. F09 remains the local pilot baseline.

> **Current research candidate:** `v8/market-data-center`. Read [V8 Market Data Center](docs/V8-MARKET-DATA.md). Collector is isolated and disabled by default; F09 local pilot preserved. No live orders or deployment.

> **Current development candidate:** `f09/local-acceptance`. Start with [F09 local installation and acceptance](docs/F09-LOCAL-ACCEPTANCE.md). Dedicated local Linux Compose pilot; real market feed blocked. Earlier candidate references below are historical.

> **Current development candidate:** `f08/security-reliability`. Read [F08 security and reliability](docs/F08-SECURITY.md) before installation or upgrade. New separated DB role secrets required; no main merge or live feed.

> **Current development candidate:** `f07/paper-trading`. Read [F07 Paper Trading](docs/F07-PAPER-TRADING.md) and F03 local setup. Paper Desk is a persisted synthetic event replay; actual market feed blocked. No live trading or production approval.

> **Current development candidate:** `f06/ai-intelligence`. Read [F06 AI research](docs/F06-INTELLIGENCE.md), [AGENTS.md](AGENTS.md) and F03 local setup. Claude Code/Codex configured, runtime not verified; Ollama optional. Simulation only.

> **Current development candidate:** `f05/data-warehouse`. Read [F05 warehouse and research report](docs/F05-WAREHOUSE.md), then the F03 runbook. Historical research only; academic data are not an approved operational feed.

> **Current development candidate:** `f04/professional-ui`. Read [F04 visual validation](docs/F04-UI.md), then the F03 runbook. No live trading or production approval.

> **Current development candidate:** `f03/reliability`. Read [F03 reliability and local setup](docs/F03-RELIABILITY.md) first. Main remains intentionally unconsolidated pending review. No live trading.

# SKLUBS Trading OS
Private algorithmic research and paper simulation prototype. No real trading or profitability claims.
## Start
Read docs/F01-AUDIT.md, docs/V7.md and docs/HANDOFF.md. Current consolidation candidate: f02/main-consolidation; see docs/F02-CONSOLIDATION.md. Copy .env.example to .env, set independent random secrets, create history/ and run docker compose up --build -d --wait. Visit http://127.0.0.1:8000, user research. Optional research worker: docker compose --profile research up -d worker.
## Verify
python -m unittest discover -s tests -v
python scripts/historical_check.py (network, pinned licensed source)
Docker smoke: tests/smoke_v5.py and tests/smoke_v7.py are CI-oriented; smoke_v7 starts a worker and restarts the terminal, only run against disposable test stack.
## Source map
paper_engine.py (simulation); quant_studio/ (indicators, strategies, data, validation, agents, queue, portfolio, stream); terminal/ (React); terminal_api.py (private API); docs/ (version docs and acceptance gates); .claude/skills/ (Claude Code guidance). Current launch target: private simulated research pilot after gates pass, not institutional-grade live trading.

## Data permission
Public feed adapters are disabled by default; see docs/F01-AUDIT.md for provider permission declarations and separate external AI data permission gate. Synthetic demo and pinned historical check remain available.

## Reproducible dependencies
Docker uses terminal/package-lock.json and requirements-v5.lock. The F02 acceptance workflow checks vulnerabilities and Chromium behavior; verify actual CI before release. Main is not the complete version until consolidation is merged.

## Local installation (F03)

With Git, Python 3 and Docker Compose installed, use `python3 scripts/setup_local.py` to prepare local configuration, then `python3 scripts/setup_local.py --start` to build and start explicitly. Existing secrets are not overwritten. See the F03 runbook for recovery and limitations.
