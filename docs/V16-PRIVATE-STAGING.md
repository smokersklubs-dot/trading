# V16 — private Coolify staging candidate

No remote deployment performed. Use a fresh project (not CRM/other production), exact reviewed commit on v16/quant-os-acceptance and root compose.v16.yaml. No automatic deploy, no public domain, no real collector service, no HFT, no Optuna/agent runtime in service containers. The root Compose is standalone, no overlay/profile ambiguity. Coolify Git Compose documentation https://coolify.io/docs/applications/builds/docker-compose and https://coolify.io/docs/applications/configuration/persistent-storage . Rendered Compose and server runtime must be checked; UI/provider defaults can differ.

## Local first, new separate pilot
On Linux Docker Compose v2 with at least 8GB RAM recommended and sufficient disk (measure target). Fresh clone. 
    python3 -m scripts.local_v16 doctor
    python3 -m scripts.local_v16 prepare
    python3 -m scripts.local_v16 start --confirm-synthetic
    python3 -m scripts.local_v16 status
    python3 -m scripts.local_v16 stop
Port 8000 must be free, prior stack not overwritten. Uses separate path-derived project name and five secrets, never prints or overwrites credentials. Stop preserves volumes. Never use down -v outside disposable CI.

## Coolify steps (human operator)
Create NEW private Git Docker Compose application at exact reviewed branch/commit. Base directory /, compose location /compose.v16.yaml. Disable automatic deployment and preview exposure. Supply five independent secrets via Coolify private env: DB_PASSWORD, APP_DB_PASSWORD, WORKER_DB_PASSWORD, MONITOR_DB_PASSWORD, TERMINAL_PASSWORD. Use >=32 alphanumeric random secrets. No provider permission or broker key. Review generated Compose; do not paste secret-resolved output into chat, repo or logs. Only terminal host 127.0.0.1:8000; no public domains/proxy routing and no public DB port. Keep dedicated backend internal network and no predefined shared networks. Ensure paper-v15 network_mode:none and no network additions, no Docker socket, nonroot, private state volume, summary-only RO mount to terminal. Verify one-shot init/bootstrap completion and UID 10015. If generated Compose differs, stop. Check image provenance/digests and dependency audit before launch.

If remote access needed, operator-approved SSH tunnel/VPN to loopback; do not publish Basic auth over public HTTP or guess a domain. Future HTTPS/SSO/MFA/proxy design requires separate review and explicit host/network controls.

## Acceptance and backups
V16 CI script verifies rendered Compose, actual isolation and package absence, 180s soak, PostgreSQL role and service heartbeats, backup/restore and navigation. This is disposable CI, not target VPS. For target: validate exact config, 24h initial soak (CPU, RSS, disk, heartbeats, safe faults), 7-day private synthetic operational pilot, rollback/restore to separate staging, independent security review. No real-data claim. Resource budgets and named volumes preserved on recreation. PostgreSQL dump via existing backup scripts, restore into disposable DB. For paper: stop runner, take consistent snapshot of whole private state via market_v15.backup_v16 snapshot SOURCE DEST --confirm-stopped; restore to NEW separate path via restore BACKUP NEW_DEST --confirm-stopped. Run as appropriate owner inside isolated helper with volumes mapped, never overwrite state. Backup integrity hashes are not encryption or authentication. Store encrypted off-host copy; audit permissions, retention, backup schedules and restore evidence. CI tests disposable new volume only; actual VPS backups not yet configured or tested. No silent auto-promotion or destructive rollback.
