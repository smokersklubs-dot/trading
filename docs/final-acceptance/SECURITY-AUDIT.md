# Audit de sécurité

Audit statique du 2026-12-07 sur `final/acceptance-audit`. Pas de test d'intrusion sur un serveur cible (aucun serveur cible accessible) ; pas d'audit indépendant.

| Contrôle | Résultat | Preuve |
|---|---|---|
| Routes de trading réel | **Aucune.** Pas d'appel `AddOrder`, `create_order`, `/0/private`, pas de clé API d'échange | recherche dans tout le dépôt ; CCXT utilisé seulement pour OHLCV public, désactivé par défaut |
| Authentification API | HTTP Basic, mot de passe ≥ 16 caractères sinon 503, comparaison à temps constant | `terminal_api.py::auth` |
| Couverture de l'auth | Tous les routeurs `/api/*` déclarés avec `dependencies=[Depends(auth)]` ; seule `/health` est publique (sans donnée) | `quant_studio/*_api.py` |
| CSRF | POST limités à `application/json` et `sec-fetch-site` same-origin | middleware `request_log` |
| En-têtes | CSP stricte, `X-Frame-Options: DENY`, `nosniff`, `no-referrer`, `no-store` | idem |
| Limitation | 180 req/min/pair, 360 global, 8 simultanées ; corps ≤ 32 Kio, délai 10 s | `ApiAdmission`, `BodyLimit` |
| Force brute | 8 échecs/min → 429 (global) | `AuthFailures` — voir BUG-007 (verrouillage possible de l'opérateur) |
| Hôtes | `TrustedHostMiddleware` : 127.0.0.1, localhost, terminal | |
| Exposition réseau | Compose publie `127.0.0.1:8000` uniquement | `compose.yaml` |
| Base de données | Rôles séparés app / worker / monitor (F08), `statement_timeout` 15 s | `db/init.sql`, `db_bootstrap.py` |
| Secrets | Aucun secret dans l'historique Git ; `.env.example` vide ; `.env*` ignorés | `git log --all --diff-filter=A` |
| Dépendances Python | Versions épinglées (`requirements-*.lock`) ; `pip-audit` en CI | workflows |
| Dépendances JS | `npm audit --omit=dev` : 0 vulnérabilité | `evidence/npm-audit.log` |
| Isolation agents IA | Paquets assainis, rôles lecture seule, pas d'accès Docker/DB | F06/F08, `tests/agent_sandbox_f08.py` (CI) |
| Données privées | Sorties réelles refusées dans le dépôt | `private()` dans `market_v20` et `reporting` |
| Arrêt d'urgence | `global_stop` (V12), halte de drawdown verrouillée, pause/stop par bot | `multi_bot_v12.control` |

## Risques résiduels

1. **Dépôt public** : toute erreur de commit exposerait des résultats. Recommandation : rendre le dépôt privé (décision du propriétaire, non modifiée).
2. HTTP Basic sans TLS : acceptable sur 127.0.0.1 ; sur le VPS, imposer un tunnel (WireGuard / Tailscale / SSH) ou un reverse proxy TLS privé, jamais d'exposition publique.
3. BUG-007 : verrouillage global de l'authentification.
4. Pas d'audit indépendant ni de test d'intrusion.
