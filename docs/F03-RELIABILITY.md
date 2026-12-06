# F03 — Fiabilité, performances et récupération

## Scope

Paper research and simulation only. This branch is based on the F02 consolidated candidate, not on production. No live trading integration, no exchange credentials, no deployment, no merge to main.

## Changes

- Reuse the validated indicator table across the 20 strategy rankings instead of recomputing it per strategy.
- Precompute the causal time series used by legacy strategies; preserve prefix-based decision semantics.
- Remove redundant calculations in rolling CCI and Ulcer Index windows.
- Preserve selected train/test window sizes in the queued job, its immutable payload and its result. Defaults remain 180/90 for old requests; old queued jobs without explicit windows still use those defaults.
- Execute research in a supervised subprocess with a 120-second compute deadline. Existing database leases still provide crash recovery; the worker does not claim to implement a heartbeat.
- Browser: retain the F02 end-to-end flows and verify the queue window settings.
- Add security headers and no-new-privileges/init settings for terminal and research worker. This is incremental hardening, not a penetration test or a security certification.
- Test backup checksum, restoration into a new temporary database on disposable CI infrastructure, and equality of populated research, strategy and job tables.
- Add an installer that creates missing local secrets without overwriting existing .env and starts Docker only when explicitly asked.

## Verification

Run the Python unit suite, the existing Docker integration workflow including the restore drill, Chromium acceptance, and the F03 regression benchmark. The latter compares 360 deterministic synthetic candles and 20 strategies against the exact F02 baseline commit 659710827424a4214ba00c398639d496a964ca0d. It asserts exact equality of the indicators and rankings before reporting timings. Runtime results are machine- and workload-dependent; this does not establish financial profitability.

## Local setup

Prerequisites: Python 3, Git, Docker Engine/Desktop with Compose plugin; available localhost port 8000. Linux/macOS shell examples:

    git clone --branch f03/reliability https://github.com/smokersklubs-dot/trading.git
    cd trading
    python3 scripts/setup_local.py
    python3 scripts/setup_local.py --start

Open http://127.0.0.1:8000, user research; the password is in your local .env. Keep the file private and never commit or paste it into a chat. Existing secrets are preserved. Windows users with Python installed can substitute py -3 for python3. To enable the optional research worker:

    docker compose --profile research up -d worker

Health and logs:

    docker compose ps
    docker compose logs --tail=100 terminal worker
    docker compose stop

Do not use docker compose down -v unless intentionally deleting local data. The installer does not install Docker, change firewall settings, or deploy remotely.

## Backup and recovery

    sh scripts/backup-db.sh backups

Protect and copy the dump and its SHA-256 file to separate private storage. The automated drill is restricted to CI and creates a uniquely named temporary database before comparison and cleanup. Do not execute it against a production database. Manual recovery must be rehearsed on a separate stack before operational use; do not overwrite existing data.

## Outstanding gates

Current CI status must be checked at the final commit. A successful CI restore does not replace operational off-site backup policy and disaster recovery testing. Independent security review, authorization for market data, image digest/hash pinning, and owner decision on repository visibility are still required before consolidation or production. No trading with real money.
