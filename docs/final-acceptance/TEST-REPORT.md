> **Complément de consolidation (2026-12-07) :** 160 tests du périmètre robot/API/reporting/V18–V20 passent sur la branche `fix/trader-unified-paper`. Voir [UNIFIED-PAPER-VALIDATION.md](UNIFIED-PAPER-VALIDATION.md) pour les commandes, les pannes injectées et le statut des gates Docker/CI. Les résultats ci-dessous restent historiques et rattachés à leurs commits.

# Rapport de tests

## Tests unitaires et d'intégration — exécutés réellement

Environnement : WSL Ubuntu, Python 3.12, dépendances `requirements-v5.lock` + `requirements-market-v8.lock` + optuna 4.6.0 + river 0.23.0. Commit **`bd10f00`** (branche contenant la passation `v20/claude-handoff`). Commande par suite : `.venv/bin/python -m unittest discover -s <suite> -v`. Journaux complets conservés hors dépôt (`evidence/linux-*.log`).

| Suite | Tests | Résultat |
|---|---|---|
| `tests` (F01–F09, V4–V16, comptabilité, droits, sécurité) | 170 | OK |
| `tests_closure` (segments, reprise, queue synthétique) | 7 | 6 OK, 1 échec d'environnement (voir ci-dessous) |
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
| `tests_v20` (métriques, courbe d'équité, `paper_runtime`, `paper_stream`, service) | 40 | OK |
| `tests_reporting` (nouveau) | 8 | OK |
| `tests_terminal_v20` (routes API lecture seule + robot trader) | 11 | OK |
| `tests_trader` (robot papier unique : comptabilité, reprise, lookahead, risque, décisions, scanner, apprentissage, rapports, exécution sur prix achat/vente) | 29 | OK |
| **Total** | **309** | **308 OK, 1 échec d'environnement, 0 ignoré** (WSL Ubuntu, Python 3.12, @ `f56ba9a`) |

`tests_closure/test_segments.py::test_one_socket_across_rotation` échoue de façon non déterministe sur ce poste le 2026-12-08 (3 ou 4 événements acceptés au lieu de 9), **aussi sur l'ancien commit `0be735f`** qui passait la veille : le collecteur V16 refuse un écart d'horloge > 2 s et le disque WSL, chargé (mises à jour système), ralentit les écritures forcées à chaque rotation. Ce n'est pas une régression du code ; à revérifier sur une machine non chargée ou en CI.

Conteneur du robot (`compose.trader.yaml`) testé localement (Docker 29.1.3 dans WSL), fixture synthétique uniquement : `config` OK, image construite, 240 barres traitées (27 716,09 € fictifs, identique à Windows), 282 rapports écrits, réseau inaccessible (`Network is unreachable`), système de fichiers en lecture seule, pulsation de santé réécrite à chaque tour. Script : `scripts-local/compose_trader_smoke.sh` (hors dépôt).

Build terminal (`npm run build`) OK. `tests/browser_v16.py` étendu à 19 modules et aux deux écrans V20 : s'exécute contre la pile privée (CI), non relancé localement. Vérification visuelle locale des deux écrans (desktop 1280 px et mobile 375 px, sans débordement horizontal) sur un banc de test hors dépôt branché sur les routes réelles.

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
