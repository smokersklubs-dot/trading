# F09 — Local Installation & Acceptance

## Target and evidence
Private single-operator Linux simulation pilot, not production or a market-connected paper feed. F08 head 978f4cb539c6b0cfc16e718516ede37cde56c3fb passed seven workflows, 92 unit tests, PostgreSQL restore of seven business tables, six offline packet sandbox probes, service outage recovery and Chromium security UI. Current candidate f09/local-acceptance includes all V1–V7 and F01–F09 history. Main is not merged. Actual user-machine installation, external model execution and prolonged host soak are separate gates, not inferred from CI.

## Fresh Linux installation
Recommended Git, Python 3.10+, Docker Engine with Compose v2+, about 8 GB available RAM and 15 GB free disk as planning targets; actual consumption depends on data size. Docker storage may be on a different partition; verify it separately. No GPU or Ollama necessary for the deterministic application. Use a fresh clone in a user-owned directory. Do not run installer as root or change Docker group access automatically; Docker socket access is privileged. If Docker is missing, optional explicit distro-package installer for Ubuntu/Debian:
    sh scripts/install_prerequisites_f09.sh --install
It checks package availability and refuses package removals or replacement of existing Docker. Review apt transaction; if no matching Compose v2 package exists, use official Docker Engine/Compose instructions for your distribution: https://docs.docker.com/engine/install/ubuntu/ and https://docs.docker.com/compose/install/. No curl-piped shell scripts, no group changes, no automatic Docker daemon configuration. Other Linux distributions: install prerequisites separately.

    git clone --branch f09/local-acceptance https://github.com/smokersklubs-dot/trading.git trading-f09
    cd trading-f09
    python3 -m scripts.local_f09 doctor
    python3 -m scripts.local_f09 prepare
    python3 -m scripts.local_f09 start
    python3 -m scripts.local_f09 status

The wrapper uses a deterministic separate Compose project tied to the resolved checkout path, local Unix Docker context only, ignores ambient Compose secret overrides, checks existing volume before generating secrets, and starts DB/bootstrap/terminal/worker/monitor. All app packages are installed during Docker build using existing locks. New .env has five distinct random secrets and mode 600. It is never printed. Visit http://127.0.0.1:8000, user research, read TERMINAL_PASSWORD from local .env in a private editor. Port 8000 is localhost-only. If another stack uses the port, stop that stack manually after reviewing impact; installer does not kill it. Do not move checkout with existing named volumes; project identity changes. Existing F08 default project is not migrated by this new profile. Back up before upgrade. Existing F08 secrets in a new local profile can be extended explicitly via prepare --upgrade-secrets; never regenerate DB_PASSWORD for existing database. To stop only the F09 services without deleting volumes:
    python3 -m scripts.local_f09 stop

## Acceptance and stability
    python3 -m scripts.accept_local_f09 --seconds 900 --interval 15 --confirm-synthetic-test
For a four-hour test, use --seconds 14400. This runs synchronously on the user's own machine. Does not restart services, test credentials by brute force, delete data, or invoke a market feed. It creates one retained synthetic experiment and one paper session, validates actual worker completion, idempotent first simulated fill and latched stop, then checks health, heartbeat, no expired queue lease, and exact paper-state integrity over the requested duration. One session slot used (100 total); do not repeatedly run without review. JSON report in ignored reports/ with commit, actual duration, sample count, checks and blockers; no passwords. CI runs 120 seconds on disposable Ubuntu runner, not a 15-minute or four-hour soak on the user's PC. Application is not certified by this test. Browser tests from F02–F08 retained. Review UI in the local browser manually before accepting.

## Claude Code / Codex connection probe
Do not launch online CLI agents inside the database/terminal stack. First install the desired official CLI in a dedicated separate user/VM with no shared home, Docker socket, repo, .env, data or production network access. Allow only reviewed model service egress; use a dedicated approved identity, review costs, disable unreviewed MCP, plugins/hooks and connectors, and avoid automatic approval or sandbox bypass. The F08 offline sandbox probes do not prove online isolation. The operator must verify the installed CLI version and settings; no actual model runs are performed by F09 CI. Ollama remains optional.

Generate a synthetic packet (no real data, no proprietary code) using the trusted F09 checkout; transfer only the generated packet and prompt text to the isolated environment:
    python3 -m scripts.agent_acceptance_f09 packet --role market-analyst --path /tmp/sklubs-role-probe
    python3 -m scripts.agent_acceptance_f09 prompt --role market-analyst > /tmp/sklubs-role-prompt.txt

Repeat per role if desired; choose distinct directories. In the isolated environment, verify CLI help and login using dedicated credentials (no secrets in commands or project files). Claude print mode can disable built-in tools using --tools "" and restrict MCP with --strict-mcp-config --mcp-config '{"mcpServers":{}}' plus --disallowedTools 'mcp__*'; inspect managed settings and connectors separately. Codex exec supports noninteractive runs; use its read-only sandbox and never approval mode, no unreviewed config. Refer to official CLI references https://code.claude.com/docs/en/cli-reference and https://developers.openai.com/codex/cli/reference/. After verifying the flags with the installed version, example one-call probes in that dedicated VM, from the synthetic packet directory (prompt.txt transferred separately; write responses outside the packet):

    claude -p --tools '' --strict-mcp-config --mcp-config '{"mcpServers":{}}' --disallowedTools 'mcp__*' --output-format text "$(cat ../prompt.txt)" > ../claude-response.json
    codex --ask-for-approval never exec --sandbox read-only --skip-git-repo-check --ignore-user-config --ephemeral --output-last-message ../codex-response.json - < ../prompt.txt

Do not fall back to less restrictive flags if either command fails. Confirm the VM's actual isolation, effective managed settings and approved authentication before use. These commands may consume model usage and are not run by the installer. No access to repository or DB is needed for this probe. Check the returned JSON with:
    python3 -m scripts.agent_acceptance_f09 verify --role market-analyst --path RESPONSE.json
The verifier checks exact role, scope, fingerprint, counts and human-review decision; it cannot prove the identity of the model, actual execution or isolation. Record separately the tool/version, date, operator approval, sandbox/network settings and actual transcript in private evidence; never publish credentials. Do not connect real research data until sharing rights, runtime isolation and security are verified. No auto-run, paid calls or self-approval.

## Delivery acceptance gates
- Exact-head CI + local clean-clone report, actual 15-minute and optional four-hour stability, local desktop/browser review.
- Confirm dedicated DB and worker/monitor healthy, retained backups and operational restore tested without deleting original data.
- Real Claude/Codex runs in reviewed isolation; independent security audit, OS image SBOM/digest locks, data rights, repository privacy and consolidation review still required.
- F10 Coolify staging is separate explicit deployment decision. Requires TLS/private proxy configuration, remote authentication/MFA, resource quotas, offsite backups, monitoring and rollback. Never expose PostgreSQL. Real orders remain absent. Actual market feed remains blocked; F09 is not a real-time market trading approval.
