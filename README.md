> **Reference branch: `main`** (consolidated V20, PR #33, 2026-12-08). `trader/` is the single paper robot. Start with the [consolidation report](docs/final-acceptance/CONSOLIDATION-REPORT.md), [the unified robot handoff](docs/final-acceptance/UNIFIED-PAPER.md) and [current status](docs/final-acceptance/FINAL-STATUS.md). Private research and fictional paper trading only; no real money, no live orders, no deployment.

# SKLUBS QUANT OS — V20 consolidated source delivery

**Start here for Claude Code:** [finalization handoff](docs/final-acceptance/HANDOFF.md) [autonomous trader product specification and remaining gaps](docs/final-acceptance/AUTONOMOUS-TRADER-SPEC.md) and [baseline status](docs/final-acceptance/BASELINE-STATUS.md).

Reference branch: `main`. All prior V1–V20/F01–F09 branch histories, `v20/claude-handoff`, `final/acceptance-audit` and `fix/trader-unified-paper` are contained in it and kept only as historical references. This is a source delivery for a private research/paper-trading candidate, not an accepted production deployment or a profitable live trading system. The older version-specific instructions are historical; preserve their safeguards. The original source tree and branch heads are recorded in [source manifest](docs/final-acceptance/SOURCE-MANIFEST.json).

## Clone the complete candidate
```bash
git clone --branch main https://github.com/smokersklubs-dot/trading.git sklubs-quant-os
cd sklubs-quant-os
git status
git rev-parse HEAD
```
For a full Git history, use the clone rather than a source ZIP. Never replace an existing user's working tree or volumes. Work on a new branch from this exact checked-out commit.

## Quick offline verification
Python 3.12; standard library only for V18–V20 tests.
```bash
python -m unittest discover -s tests_v18 -v
python -m unittest discover -s tests_v19 -v
python -m unittest discover -s tests_v20 -v
python -m scripts.benchmark_tournament_v20
```
The benchmark is synthetic only; no real market history, paid API, credentials, or orders. Do not interpret it as profitability.

## Private local staging (operator-approved, synthetic only)
Read [V16 private staging](docs/V16-PRIVATE-STAGING.md), [remaining release gates](docs/V16-RELEASE-CLOSURE.md) and [independent review](docs/V16-INDEPENDENT-REVIEW.md). Use a new Linux/Docker Compose project, not the existing CRM or another production stack.
```bash
python3 -m scripts.local_v20 doctor
python3 -m scripts.local_v20 prepare
# Only after operator approval and review of configuration:
python3 -m scripts.local_v20 start --confirm-synthetic
python3 -m scripts.local_v20 status
```
Terminal loopback: http://127.0.0.1:8000. This starts one synthetic `trader` runtime and its terminal. V15/V20 paper services are opt-in references; the launcher refuses an already active reference in the same project. A finished synthetic replay and its heartbeat do not establish continuous market operation. Verify dependencies, current tests, target resources, credentials and isolation first. Stop preserves volumes. Never use destructive volume commands.

## Source and documentation
| Area | Entry points |
|---|---|
| Terminal frontend / backend | `terminal/`, `terminal_api.py`, `quant_studio/` |
| Data warehouse / market archive | `warehouse_f05.py`, `market_v8/`, `market_v16/` |
| Opportunity scanner, intraday, execution | `market_v9/`, `market_v10/`, `market_v11/`, `market_v13/` |
| Canonical paper robot and shared ledger | `trader/`, `quant_studio/trader_api.py`, `terminal/src/AutonomousTrader.jsx` |
| Preserved reference simulators | `quant_studio/multi_bot_v12.py`, `market_v15/`, `market_v20/paper_runtime.py`, `market_v20/paper_stream.py` |
| Research and intelligence | `market_v14/`, `market_v17/`, `market_v18/` |
| Real-history research interface | `market_v19/`, [V19 docs](docs/V19-REAL-MARKET-ALPHA.md) |
| Alpha Tournament | `market_v20/`, [V20 docs](docs/V20-ALPHA-TOURNAMENT.md) |
| First authorized market campaign | [Campaign protocol](docs/V20-FIRST-REAL-CAMPAIGN.md) |
| Agents, tests, installation | `.claude/`, `.codex/`, `AGENTS.md`, `CLAUDE.md`, `tests*/`, `scripts/`, `compose.v16.yaml`, `.github/workflows/` |

## Hard constraints
No real-money orders, leverage, exchange account keys, automatic promotion, unreviewed deployment or main merge. No Kraken message at present. Free authorized data only; no new paid subscriptions or unbounded model calls. The repository is public; no raw restricted data, private strategy IP, credentials, user data or real derived reports may be published. Keep private history and runtime state outside this checkout. HFT remains quarantined. Read [AGENTS.md](AGENTS.md) for role boundaries and review requirements.

The preceding README is preserved in [historical README](docs/archive/PRE-HANDOFF-README.md), for reference only.
