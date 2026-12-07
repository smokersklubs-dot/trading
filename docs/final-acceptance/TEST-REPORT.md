# Rapport de tests

## Tests unitaires et d'intégration — exécutés réellement

Environnement : WSL Ubuntu, Python 3.12, dépendances `requirements-v5.lock` + `requirements-market-v8.lock` + optuna 4.6.0 + river 0.23.0. Commit **`2e7b4e36ad595b5685a151ba80ef6a741bede1d9`**. Commande par suite : `.venv/bin/python -m unittest discover -s <suite> -v`. Journaux complets conservés hors dépôt (`evidence/linux-*.log`).

| Suite | Tests | Résultat |
|---|---|---|
| `tests` (F01–F09, V4–V16, comptabilité, droits, sécurité) | 170 | OK |
| `tests_closure` (segments, reprise, queue synthétique) | 7 | OK |
| `tests_v8` | 6 | OK |
| `tests_v9` | 3 | OK |
| `tests_v10` | 3 | OK |
| `tests_v11` | 2 | OK |
| `tests_v13` | 1 | OK |
| `tests_v14` | 2 | OK |
| `tests_v15` | 4 | OK |
| `tests_v17` | 10 | OK |
| `tests_v18` | 7 | OK |
| `tests_v19` | 6 | OK |
| `tests_v20` (dont 3 nouveaux : métriques) | 15 | OK |
| `tests_reporting` (nouveau) | 6 | OK |
| **Total** | **242** | **242 OK, 0 échec, 0 ignoré** |

Sous Windows natif (Python 3.12) : V18, V19, V20, reporting OK ; les suites utilisant `fcntl`/fsync de répertoire/liens symboliques échouent à l'import (BUG-008, plateforme non cible).

## Autres vérifications exécutées

| Vérification | Commande | Résultat |
|---|---|---|
| Benchmark tournoi synthétique | `python -m scripts.benchmark_tournament_v20` | OK (0 et 2 bots sélectionnés, portes rejetées) |
| Build frontend | `npm ci && npm run build` | OK |
| Audit JS | `npm audit --omit=dev` | 0 vulnérabilité |
| CI GitHub PR #29 (commit `2a84f1f`) | Paper engine, Terminal V5 (intégration Docker), V20 | verts |

## Non exécuté dans cet audit (et pourquoi)

| Catégorie | Raison | Disponible en CI ? |
|---|---|---|
| Tests navigateur Playwright | Pas de Docker sur la machine d'audit | Oui (`tests/browser_*`) |
| Smoke Docker / redémarrage / restauration | Idem | Oui (`smoke_*`, `verify-restore-ci.sh`) |
| Tests de charge sur cible | Pas de serveur cible | Benchmarks synthétiques seulement |
| Tests de panne réseau réelle | Pas de flux réel autorisé | Boucle locale WebSocket (V8) |
| **Endurance 24 h et 7 jours** | Doivent tourner sur l'environnement cible en temps réel ; non lancés | Non — un soak CI de 180 s n'est **pas** une preuve d'endurance |
| Audit indépendant | Exige un relecteur tiers | Non |

## Commande d'endurance à lancer sur la cible

```
python3 scripts/soak_v16.py --duration 24h --confirm-synthetic --password-file ~/.sklubs-terminal-password --output ~/sklubs-private/soak-24h.jsonl
python3 scripts/soak_v16.py --duration 7d  --confirm-synthetic --password-file ~/.sklubs-terminal-password --output ~/sklubs-private/soak-7d.jsonl
```
