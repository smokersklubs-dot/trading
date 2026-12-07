# V14 — Autonomous Research Lab

## Scope and baseline

V14 branches from V13 ece8a06f0a42d16f47e7d3dc6d723a87ada7b00d. Seven of eight V13 workflows passed. V13 native HftBacktest diagnostic remains FAILED: order status FILLED, leaves 0, executions 0.4 and 0.6 declared but position 0.6. Root cause unresolved, do not claim parity or suppress the failed check. V14 uses the existing Python V13 offline simulator only, with fixed execution/risk configuration. No real data ingestion, market feed, broker order, model invocation, autonomous deployment or main merge. No profitability claim.

## Preregistered strategy factory

Optuna 4.6.0 (MIT, https://github.com/optuna/optuna) installed in isolated Python research venv, not terminal or worker runtime. GridSampler seed 42, sequential n_jobs=1, fixed complete 192-policy grid (4 x 4 x 4 x 3). The search is a filter layer on actual V9/V11 signals, not optimization of every underlying indicator or new executable strategy:
- group: all, scalp, intraday, trend_reversal;
- cooldown per strategy/symbol: 0, 15, 60, 180 seconds between accepted filter signals;
- minimum V9 heuristic candidate score: 0, 55, 65, 75 (not probability);
- minimum absolute V11 5m context move: 0, 10, 30 basis points.
All values are engineering research assumptions, not trading advice. Strict schema rejects unknown fields, booleans in integer fields and out-of-grid values. Costs, latency, allocation, risk, source/market rights and execution authority cannot be proposed or modified. Baseline fixed to all signals and no added filters. Identical filtered signal sequences on a given block and profile reuse exactly the same deterministic simulation: report trial count AND unique replay count. No inflated count of independent backtests. Journal includes every completed grid trial and rejected gates; unexpected engine/invariant error aborts the study and CI retains failure logs, rather than silently ranking a broken run.

## Chronological protocol

Verify V8 physical/logical hashes and use V11 causal closed bars plus V9 score at same observation sequence. Require one or two distinct synthetic captures, clean complete archive, >=40 minutes of common warmed context. Current synthetic fixture: 9h per market, approximately 8h warmup. Split common warmed interval into four equal chronological half-open blocks A/B/C/D. Use complete observation stream inside each evaluated block; only past observations form the signals. All blocks reset separate 10,000 virtual-unit wallets (including cooldown state). No capital compounding or carry across blocks. This deliberately short window may leave positions unresolved and is not sufficient statistical validation.

Fold 1: complete grid A only, choose best admissible policy deterministically before evaluating B. Freeze choice and measure B reference, fixed baseline and stress.
Fold 2: complete same preregistered grid on A+B (B is now development), choose deterministically before evaluating C. Measure C reference, baseline and stress. Do not select or change policy based on C.
D: metadata boundaries only in report; no evaluation or metrics in V14. Full input archive is verified and causal features built before slicing; D is not passed to evaluator, but this is not cryptographic/separate-custodian holdout isolation. Fixture was already exposed in V11/V13, so D is NOT genuinely unseen evidence. A new locked real-market holdout and independent reviewer required before any operational paper promotion. Never reuse exposed windows as final holdout.

Objective per block = marked return (%) minus observed max drawdown (%) minus 100 when no completed position, unresolved position or risk halt. Prefer admissible development rows, then mean score, deterministic policy hash for tie. If none eligible, retain a diagnostic selection and reject. Each forward gate requires development eligibility, >=2 closed positions, no unresolved exposure/halt, positive marked return, score at least fixed baseline, and stress with >=2 closed positions, no halt/unresolved and positive marked return. Difference between development and forward scores is descriptive, not statistical proof of overfitting. Failure in either fold => rejected. Even passing both => human_review_required; promotion_allowed ALWAYS false. No Sharpe significance or financial readiness claim. Synthetic, limited data and overlapping tested hypotheses mean multiple-testing bias remains.

## Immutable plan and journal

Inputs bind manifest hashes, fixed grid, seed, engine versions, risk and execution assumptions, chronological boundaries. Operator CLI plan then explicit exact plan SHA confirmation for run; demo is an explicit built-in fictional plan. SHA is integrity/identity, not human identity authentication or a security signature. Reuse bounded V9 immutable journal (JSONL and SHA256 manifests); latest summary bounded and readable via existing authenticated terminal mount. Full trial journal local owner-only. V14 is synthetic-only; real-source archives fail closed even if provider env variables exist. No automatic collection, scheduling or network in the lab.

    python -m venv .research-test
    .research-test/bin/python -m pip install -r requirements-research-v14.txt
    mkdir -p history/research-v14
    chmod 755 history/research-v14
    .research-test/bin/python -m market_v14 demo
    .research-test/bin/python -m market_v14 plan SESSION_UUID
    .research-test/bin/python -m market_v14 run SESSION_UUID --confirm-plan-sha PLAN_SHA
    .research-test/bin/python -m market_v14 verify RUN_ID

Keep raw data and journal out of Git. CI records resolved dependency versions and audits package vulnerabilities; transitive dependencies not yet hash-locked. UI /api/research-v14/status is read-only and private. AI Research Center shows grid/trial/replay counts, four windows, fold results, baseline/stress, top development policies and explicit decision. No HTTP optimizer, model, order or promotion route.

## Claude Code / Codex handoff

The F06/F08/F09 agents remain read-only research roles. For synthetic verified report:
    .research-test/bin/python -m market_v14 agent-packet RUN_ID --role quant-researcher
    .research-test/bin/python -m market_v14 agent-packet RUN_ID --role strategy-optimizer
Export the packet to a separate reviewed isolated user/VM, with no repo runtime secrets, Docker socket, broker access, DB or raw captures; only approved egress and explicit human authorization for actual model calls. Packet includes allowed grid and fold-2 development aggregates only, excludes C/D, raw market rows, paths and source manifests. Agent returns only JSON {schema:1, plan_id, policy, rationale}; operator validates locally:
    .research-test/bin/python -m market_v14 review-proposal RUN_ID PROPOSAL.json
Review validates schema and plan identity, not author, authenticity or actual quality. It returns human_review_required, never executes or approves. No auto self-modification or strategy promotion. No model invocation performed in V14 tests. For future real-data research and external AI sharing obtain separate supplier permissions and independent protocol. See F09 isolation guidance.

## Remaining V13 / V15 gates

V13 native diagnostic is still a release blocker; preserve exact discrepancy and investigate pinned upstream binding/state accounting. Do not fix by adjusting expected results or using reported order status as position ledger. V14 deliberately isolates HFT. V15 requires separately approved provider rights, scalable bounded collection with durable WAL/chunks and explicit gap handling, verified time sync, continuous 8h+ V11 warmup or justified context redesign; current V8 capture max 900s cannot supply this. Need actual venue metadata, measured costs/latency, storage/retention, fresh chronological data and independent validation. F10 private Coolify staging, backups/restore, access control, real agent acceptance, main consolidation and independent audit remain pending. No real trading.
