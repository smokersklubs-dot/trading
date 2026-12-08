# V18 — Autonomous Alpha Discovery / first isolated research slice

Base: V17 c173d2083242dfe297c53408b9d074c4046429c0. V8–V17 already include partial market data, scanner, execution, multi-bot, research, real-time synthetic paper and news work. Do not fork the obsolete V8. Preserve all V16 release gates and V17 budget/rights rules.

## Scope and evidence

This change adds a catalog of **12 hypothesis families / 120 parameter candidates**, not 120 implemented strategies or market backtests. It adds a fixed synthetic daily-return screen and an inert structured proposal boundary for a future RD-Agent / Claude / Codex integration. The catalog defines one research parameter per candidate and minimum data dependencies; complete entry/exit, sizing, price availability, cost, venue and horizon contracts must be specified and frozen before an actual experiment. Derivative and HFT candidates are quarantined; no order path, credentials, data download, paid API, model invocation or runtime wiring. No change to existing wallet, risk limits, source gates, UI or deployment. All outputs have promotion and execution disabled.

## Why this design

- Bailey & Lopez de Prado, The Deflated Sharpe Ratio (2014): https://doi.org/10.3905/jpm.2014.40.5.094 — motivates registering all trials and correcting selection bias. This slice does NOT implement DSR.
- Microsoft R&D-Agent-Quant: https://arxiv.org/abs/2505.15155 ; https://github.com/microsoft/RD-Agent — automated factor/model research, reported evidence on equities, not proof on crypto. No installation or model call here. Qlib https://github.com/microsoft/qlib is a separate candidate.
- Review upstream licenses, pinned revision, dependency supply chain, model budget, generated code and data/AI rights first. Run in an isolated disposable environment with no secrets, exchange endpoints, host Docker socket, runtime wallet or forward/holdout data. No arbitrary generated code may enter the trusted runner. A future adapter may translate permitted outputs into the fixed JSON proposal only. The operator must independently review it and preregister a NEW experiment. Agent never approves or deploys.

## Reproducible screen

Python standard library only:
    python -m market_v18 catalog
    python -m market_v18 demo
    python -m unittest discover -s tests_v18 -v

Synthetic fixture generates daily fractional gross returns and explicit costs; it is deliberately constructed with a positive-effect example, noise and a cost trap. Labels are catalog IDs for schema testing, not output of those trading algorithms. A registered plan binds candidate IDs, UTC daily period, fixed reference benchmark, multiplicity budget (at least 120 and inclusive of all earlier related attempts), bootstrap seed, block sizes and stress rule; approval is a hash check, NOT evidence of prior time stamping, independence or source authenticity. Record external time-stamped plans and every trial including failures before viewing a held-out result. Use fresh dates, purging/embargo for overlapping labels, and immutable input/output provenance. Never relabel the exposed historical F05 evaluation as unseen.

For each candidate the screen requires every daily row, in order, and all registered batch candidates. No silently dropping a failed row. Gross and cost are returns as fractions of beginning-of-day equity. Reference is an externally supplied net daily benchmark series in the synthetic contract; cash is zero. Compound daily equity; report daily mean, drawdown and naive descriptive 365-day Sharpe (not a serial-correlation-adjusted inference). Stress doubles costs on the SAME realized return path; full re-simulation with spread, latency, fills, adverse selection, funding and changing behavior still required. One-sided centered circular block bootstrap (8191 replicates, 5/10/20 day blocks) of stressed mean over cash and paired excess over fixed benchmark; worst approximate p-value across comparisons and blocks, Bonferroni adjustment for declared total strategy attempts. Finite bootstrap resolution makes large trial budgets conservative; stationarity and inference assumptions need independent review. This is not a validated institutional statistic or guarantee; any synthetic pass is just a fixture outcome. No real-data input accepted by the CLI.

## Original F09–F20 crosswalk / next acceptance

| Requested module | Existing baseline | V18 or next evidence |
|---|---|---|
| F09 live market data | V8/V15/V16/V17 | Actual reviewed free source rights, capture and quality evidence not yet obtained |
| F10 research center | V14/V17 | V18 reference/candidate registry; versioned evidence ingestion remains |
| F11 RD-Agent | candidate | V18 inert proposal boundary; upstream isolated execution still pending |
| F12 strategy factory | V14 | V18 hypothesis catalog; implement and test causal rules separately |
| F13 L2/liquidations | V8/V17 | Real completeness, unit/side review required |
| F14 economics/sentiment | V17 | Official news metadata; causal event study and AI rights pending |
| F15 regimes | V17 | Real forward ablations and independent review pending |
| F16 cost simulator | V13 | V18 double-cost return-path sensitivity; native HFT discrepancy unresolved |
| F17 bot competition | V12 | Shared virtual portfolio and independent attribution on reviewed data pending |
| F18 statistics | V14 + V18 | Synthetic screen; independent research design and fresh evidence pending |
| F19 portfolio | V12/V15 | Keep existing deterministic risk engine; no change |
| F20 daily report | existing reports | Daily real paper journal, actual elapsed duration, costs and benchmark pending |

Start with operator-reviewed liquid spot data, exact source permissions and causal chronological baselines. Only then connect a separate reviewed real-data paper driver; no leverage, real funds or live orders. Original target is a 10,000 EUR fictional shared wallet and 24/7 monitoring, NOT a currently operating service. Test availability on the target, actual 24h/7d endurance, independent audit and 90–180 days forward paper observation; duration alone does not establish significance.

Public repository warning: use only synthetic fixtures and public references here. Do not commit proprietary signals, secrets, raw restricted market data or actual strategy performance before owner review of repository visibility. No visibility change or main merge in this PR.
