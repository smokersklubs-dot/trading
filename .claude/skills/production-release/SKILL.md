---
name: production-release
description: Audit, test and prepare the private SKLUBS research terminal for safe staging delivery.
---
Read docs/HANDOFF.md and CLAUDE.md. Work from V7 branch, preserve existing changes, inspect stacked PRs. Run unit and integration CI, browser E2E, dependency/license audit, migration and backup/restore tests. No real credentials or order routes. Verify TLS/private access, rate limits, secrets, monitoring, queue recovery. Do not deploy to Coolify without explicit approval. List failed gates and evidence, never claim zero bugs or institutional readiness. 
