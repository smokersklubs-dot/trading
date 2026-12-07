# Déploiement privé

Plateforme cible : **Linux** (Ubuntu 24.04 recommandé) ou WSL2. Windows natif non supporté (BUG-008).

## 1. Installation locale Linux

Prérequis : Git, Python 3.12, Docker Engine + Compose v2.

```
git clone https://github.com/smokersklubs-dot/trading.git && cd trading
git checkout final/acceptance-audit
python3 scripts/setup_local.py            # crée .env avec secrets aléatoires distincts (jamais écrasés)
python3 scripts/setup_local.py --start    # build + démarrage explicite
```

Terminal : http://127.0.0.1:8000, utilisateur `research`, mot de passe dans `.env`. Worker de recherche optionnel : `docker compose --profile research up -d worker`.

Environnement de recherche séparé (jamais dans le conteneur terminal) :

```
python3.12 -m venv .venv && .venv/bin/pip install -r requirements-v5.lock -r requirements-market-v8.lock optuna==4.6.0 river==0.23.0
for d in tests tests_closure tests_v8 tests_v9 tests_v10 tests_v11 tests_v13 tests_v14 tests_v15 tests_v17 tests_v18 tests_v19 tests_v20 tests_reporting; do .venv/bin/python -m unittest discover -s $d; done
```

## 2. VPS Contabo + Coolify (non réalisé — accès cible requis)

1. Coolify : ressource « Docker Compose » depuis `compose.v16.yaml`, dépôt privé ou clé de déploiement en lecture seule.
2. Variables d'environnement dans Coolify (jamais dans Git) : `DB_PASSWORD`, `TERMINAL_PASSWORD`, `APP_DB_PASSWORD`, `WORKER_DB_PASSWORD`, `MONITOR_DB_PASSWORD` (aléatoires, distincts, ≥ 16 car.).
3. **Pas de domaine public.** Accès par WireGuard/Tailscale ou tunnel SSH vers `127.0.0.1:8000`. Si un proxy est inévitable : TLS + liste blanche IP + authentification supplémentaire.
4. Volumes nommés pour PostgreSQL et `history/` ; stockage privé `~/sklubs-private` (700) pour résultats réels.
5. Préflight lecture seule : `python3 scripts/target_preflight_v16.py`.

## 3. Sauvegardes et restauration

- Sauvegarde : `sh scripts/backup-db.sh /chemin/sauvegardes` (pg_dump format custom + SHA256, jamais d'écrasement).
- Planifier (cron/Coolify) quotidiennement + copie hors serveur chiffrée.
- Restauration testée en CI : `scripts/verify-restore-ci.sh`. **À rejouer sur la cible** : restaurer dans une base vierge et comparer les comptes de lignes / dernier événement.

## 4. Exploitation

| Besoin | Moyen |
|---|---|
| Santé | `GET /health` |
| Journaux | `docker compose logs --tail=200` |
| CPU/RAM/disque | `scripts/storage_v16.py`, supervision Coolify |
| Arrêt d'urgence (paper) | `global_stop` du superviseur ; `docker compose stop` |
| Redémarrage sûr | `docker compose up -d --wait` ; reprise par le journal (tests de reprise V15/V16) |
| Rapports | `python -m reporting --snapshots … --kind daily --day AAAA-MM-JJ --output ~/sklubs-private/reports` via cron |

## Blocages

Accès VPS non fourni ; Coolify non configuré ; aucune restauration réelle ni endurance sur cible effectuée.
