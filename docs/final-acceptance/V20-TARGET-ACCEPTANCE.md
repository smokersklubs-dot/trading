> **Référence historique :** les preuves et soaks ci-dessous concernent `paper_service`. Le robot canonique est désormais `trader/` ; voir [UNIFIED-PAPER.md](UNIFIED-PAPER.md). Ces preuves ne qualifient pas son endurance.

# V20 — Target installation and endurance

Current change is deployment tooling, NOT a completed owner-PC/VPS installation. Only private synthetic pilot allowed. No real money, Kraken contact, paid data, RD-Agent calls or public domains.

## Target operator (Claude Code on Linux)
Use a fresh dedicated checkout on Linux with Git, Python 3.12 recommended, local Docker Engine and Compose v2. Measure RAM/disk; 8 GiB recommended as starting point, not a guarantee. Never use the CRM stack, overwrite .env, stop unrelated services, or delete volumes. If port 8000 is occupied, stop and ask for an approved alternative; do not alter another app.

    python3 -m scripts.local_v20 doctor
    python3 -m scripts.local_v20 prepare
    python3 -m scripts.local_v20 check
    python3 -m scripts.local_v20 start --confirm-synthetic
    python3 -m scripts.local_v20 status

The launcher derives a dedicated project name from the checkout path, creates or preserves five independent secrets (never prints them), verifies the merged V16+V20 configuration, all named volumes scoped to project, V20 network isolation, private state and readonly summary mount, loopback-only terminal. The running service must still be inspected on the actual host, including container permissions, image provenance and resources. Use http://127.0.0.1:8000, login research; local .env contains password. Autonomous Trader V20 under BOT & EXECUTION. For remote VPS use an approved SSH tunnel or private VPN. No public domain. Coolify: use a separate app/project and review its rendered definition and runtime equivalent to the local Compose; do not assume overlay handling or network settings. Do not mount Docker socket in paper. For stop: python3 -m scripts.local_v20 stop (volumes kept).

## Endurance
The service now emits an instance ID distinct for each start. The wall-clock soak validates fresh authenticated V20 snapshots, service/DB status, no live orders, unchanged session and process instance, monotonic journal/observations and no mutation of completed wallet. It records actual monotonic elapsed time, sample gaps, report hashes, disk free space, and final pass/fail marker. The CI short smoke is 20 real seconds; not 24h or 7d. Synthetic replay is finite (300 observations) and then idles; this tests service availability only, not continual trading or returns. Actual owner-target runs remain pending.

    mkdir -m 700 "$HOME/sklubs-quant-evidence"
    python3 -m scripts.soak_v20 --duration 24h --interval 30 --output "$HOME/sklubs-quant-evidence/v20-24h.jsonl" --confirm-synthetic
    python3 -m scripts.soak_v20 --duration 7d --interval 30 --output "$HOME/sklubs-quant-evidence/v20-7d.jsonl" --confirm-synthetic

Use an operator-managed long-lived session; interrupted file is not a pass. Output outside Git, exclusive create. If Coolify uses externally injected secrets, supply a separate owner-only password file via --password-file, never secret on command line. Restore/restart testing is a separate gate; V20 SQLite backup/restore on target not yet proven. Keep previous V16 gates.

## Data acquisition preflight
CryptoHFTData docs: https://www.cryptohftdata.com/docs/rest-symbols ; https://www.cryptohftdata.com/terms ; https://www.cryptohftdata.com/pricing ; https://www.cryptohftdata.com/docs/data-gaps-and-corrections . Published free internal research scope; no redistribution or downstream product rights. Hourly files, delayed by about 15 min after close; history from June 2025, known gaps. Upstream rights, symbol semantics, actual file coverage and AI-use permissions still require review. The catalog could not be reached in the chat environment. Run metadata-only discovery on the target, no key, no signup, no market files:
    python3 -m scripts.probe_cryptohft_v20 --confirm-metadata-only --output "$HOME/sklubs-quant-evidence/catalog.json"
Ten bounded queries, exact candidate names only, local report with errors and hashes. No actual data acquisition or license certification. If both pairs exist on same spot venue, next review exact source rights and file schema, sample complete historical partitions privately, measure gaps, normalize without fabrication, then use V20 local import and preregistered tournament. Do not connect this delayed data as live scalping. Separate true real-time read-only provider still required. No contacting Kraken now.

## RD-Agent
See V20-PAPER-COCKPIT.md and upstream https://github.com/microsoft/RD-Agent/blob/main/docs/installation_and_configuration.rst . Use a separate disposable Linux VM (Python 3.11) with reviewed pinned dependencies/wheelhouse, its own Docker and restricted model endpoints, not host wallet, DB, secrets, or holdout. Keep signed artifact verification on. Install reviewed package only after owner approves environment; pip check and upstream health check; actual agent run separate. No install or paid API performed by this change.
