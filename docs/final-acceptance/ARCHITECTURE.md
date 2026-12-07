# Architecture — SKLUBS QUANT OS

Plateforme privée, locale d'abord, de recherche quantitative et de paper trading fictif (spot BTC/EUR, ETH/EUR, sans levier). **Aucune route d'ordre réel n'existe.**

## Vue d'ensemble

```
            ┌──────────────── Terminal React (terminal/, Vite) ───────────────┐
            │  Marché · Stratégies · Résultats · Classement · Journal ·        │
            │  Centre de contrôle (V5–V16 : Paper Desk, Warehouse, IA, V8–V16) │
            └───────────────▲──────────────────────────────────────────────────┘
                            │ HTTP Basic, same-origin JSON, 127.0.0.1:8000
            ┌───────────────┴──── terminal_api.py (FastAPI) ───────────────────┐
            │ auth + rate limit + body limit + CSP + TrustedHost                │
            │ routeurs quant_studio/*_api.py (tous sous Depends(auth))           │
            └───────┬───────────────────────┬──────────────────────┬───────────┘
                    │                       │                      │
         PostgreSQL (db/init.sql)    worker (os_worker,     paper service isolé
         journal d'événements,       os_queue) — profil     (V15, synthétique
         rôles séparés F08           « research »           uniquement)
```

Modules de recherche hors runtime (CLI, environnements séparés) :

| Couche | Modules | Rôle |
|---|---|---|
| Moteur papier | `paper_engine.py`, `quant_studio/lab.py`, `walkforward.py` | Backtest mono-actif, signal à la clôture, exécution ouverture suivante |
| Indicateurs / stratégies | `quant_studio/indicators.py`, `advanced.py`, `strategies.py` | Indicateurs causaux, règles déclaratives sans `eval` |
| Données | `market_v8` (collecteur archivé, désactivé), `market_v16` (segments), `market_v20/data.py`, `prepare_kraken.py` | Import local vérifié par SHA256, sans comblement de lacunes |
| Scanner / scalping / day | `market_v9`, `market_v10`, `market_v11` | Observations historiques, contrefactuels indépendants |
| Portefeuille partagé | `quant_studio/multi_bot_v12.py` | 10 000 € fictifs, réservations, `Decimal`, réconciliation à chaque pas |
| Exécution simulée | `market_v13` | Modèle Python ; HftBacktest natif en quarantaine |
| Recherche autonome | `market_v14` (Optuna borné), `market_v17` (River, actualités officielles), `market_v18` (hypothèses pré-enregistrées) | Aucune promotion automatique |
| Recherche réelle | `market_v19`, `market_v20` | Tournoi 20 modèles × 6 fenêtres = 120 variantes, 10 bots |
| Reporting | `reporting/` (nouveau) | Rapports J/H/M, données manquantes ≠ 0 € |

## Consolidation des versions

Toutes les branches distantes (`v2/…` → `v20/alpha-tournament`, `f01/…` → `f09/…`, `main`) sont des **ancêtres linéaires** de `v20/alpha-tournament` (vérifié par `git rev-list --count origin/<b>..origin/v20/alpha-tournament`, aucune branche n'a de commit absent de V20). La branche `final/acceptance-audit` est donc déjà la branche consolidée ; aucune fusion n'a été nécessaire.

| Version | Module principal | Tests |
|---|---|---|
| V1–V4 | `paper_engine.py`, `quant_studio/` | `tests/test_paper_engine.py`, `test_quant_studio.py`, `test_v4.py` |
| V5 | Terminal React | `tests/test_v5.py` + `browser_*` (CI) |
| V6 | `research_v6.py` | `tests/test_v6.py` |
| V7 | OS institutionnel, worker, queue | `tests/test_v7.py` |
| V8 | Market Data Center | `tests_v8`, `tests/test_v8.py` |
| V9 | Opportunity Scanner | `tests_v9`, `tests/test_v9.py` |
| V10 | Scalping | `tests_v10`, `tests/test_v10.py` |
| V11 | Day trading | `tests_v11`, `tests/test_v11.py` |
| V12 | Multi-Bot Supervisor | `tests/test_v12.py` |
| V13 | Execution Simulator | `tests_v13`, `tests/test_v13.py` |
| V14 | Autonomous Research | `tests_v14`, `tests/test_v14.py` |
| V15 | Real-Time Paper (synthétique) | `tests_v15`, `tests/test_v15.py` |
| V16 | Sécurité / consolidation | `tests/test_v16.py`, `tests_closure` |
| V17 | Market Intelligence | `tests_v17` |
| V18 | Alpha Discovery | `tests_v18` |
| V19 | Real Market Research | `tests_v19` |
| V20 | Alpha Tournament | `tests_v20` |
| Final | Reporting | `tests_reporting` |

## Frontières de sécurité

- Les agents IA n'ont accès ni aux secrets, ni à la base runtime, ni au portefeuille, ni aux données réservées (voir AI-AGENTS.md).
- Les résultats sur données réelles s'écrivent **hors du dépôt** (`private()` refuse tout chemin dans le dépôt).
- Drapeaux figés dans chaque résultat : `execution_allowed=False`, `promotion_allowed=False`, `live_orders=False`.
