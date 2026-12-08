# Registre des anomalies — SKLUBS QUANT OS

Branche `final/acceptance-audit`, base `v20/alpha-tournament` @ `2a84f1f`. Audit du 2026-12-07.
Criticité : **Critique** (perte de capital fictif, faux résultat, faille exploitable) · **Majeur** (exigence non remplie) · **Moyen** · **Mineur**.

| ID | Criticité | Module | Anomalie | Statut | Correction / preuve |
|---|---|---|---|---|---|
| BUG-001 | Majeur | `market_v20/tournament.py` | Sharpe, Sortino, profit factor, taux de réussite, espérance et P&L par aller-retour absents des résultats du tournoi (exigés §6). | **Corrigé** | Commit `9bd76bb` : fonction `performance()`, champ `metrics` dans chaque simulation. Valeurs indéfinies = `None`, jamais 0 ni infini. Test `tests_v20/test_metrics.py` (3 tests) : le P&L des allers-retours se réconcilie avec l'équité finale. |
| BUG-002 | Majeur | (absent) | Aucun rapport quotidien / hebdomadaire / mensuel. | **Corrigé (moteur)** | Commit `6118bbb` : paquet `reporting/`. Absence de données → `None` + raison, jamais 0 €. Refus des sources mélangées / non étiquetées / non chronologiques / cash négatif. Test d'intégration réconcilié avec le portefeuille partagé V12. 6 tests `tests_reporting/`. Planification automatique (cron) non installée : nécessite le serveur cible. |
| BUG-003 | Majeur | `terminal/`, `quant_studio/*_api.py` | V17–V20 (Market Intelligence, Alpha Discovery, Real Market Research, Alpha Tournament) et le reporting ne sont accessibles qu'en CLI ; aucune route API ni écran dans le terminal. | Partiellement corrigé | V20 et reporting : routes lecture seule `/api/tournament-v20/*`, `/api/reports/*` (résultats privés hors dépôt via `V20_RESULTS_DIR` / `REPORT_SNAPSHOTS`) + écrans « Alpha Tournament » et « Rapports » (`terminal/src/AlphaTournamentV20.jsx`, `ReportsV20.jsx`), tests `tests_terminal_v20`, `tests/browser_v16.py`. Restent V17 (actualités), V18, V19. |
| BUG-004 | Majeur | `quant_studio/multi_bot_v12.py` | Le superviseur V12 consomme des intentions **scriptées synthétiques** (`fixture_signal`), pas les 120 variantes V20. | **Corrigé hors V12** | Nouveau moteur `trader/` : les 120 variantes V20 (10 bots) pilotent un portefeuille papier persistant (Decimal, SQLite) avec risque, apprentissage, news et rapports quotidiens. V12 reste une démo synthétique, non utilisée par le robot. |
| BUG-005 | Critique (HFT seulement) | HftBacktest natif | Défaut amont de comptabilisation des exécutions partielles (issue nkaz001/hftbacktest#316, PR #323 non fusionnée). Position locale 0,6 au lieu de 1,0. | **Quarantaine maintenue** | Hors runtime terminal/worker/paper (V16). Ne pas lever avant correction amont vérifiée. |
| BUG-006 | Moyen | `market_v20/data.py` | Les archives Kraken OHLCVT omettent les intervalles sans transaction ; le chargeur rejette (à juste titre) toute lacune → 1 min / 5 min pratiquement inutilisables. | Ouvert (comportement voulu) | Ne pas combler artificiellement. Il faut un moteur tolérant aux lacunes (signal invalidé, pas d'exécution sur barre absente). Commencer en 1 j / 1 h. |
| BUG-007 | Moyen | `quant_studio/security_f08.py` | `AuthFailures` est un compteur global : 8 échecs/min bloquent aussi l'opérateur légitime (déni de service de connexion). | Accepté (risque résiduel) | Mitigé par l'écoute `127.0.0.1` seulement. En déploiement : accès via VPN/tunnel privé, jamais exposé publiquement. |
| BUG-008 | Mineur | V8–V17, closure | Utilisation de `fcntl`, `fsync` de répertoire, liens symboliques → suites en échec sous Windows natif (24 erreurs d'import / OSError). | Accepté | Plateforme cible Linux. 233/233 tests OK sous Linux (WSL Ubuntu, Python 3.12). Documenté dans DEPLOYMENT.md. |
| BUG-009 | Moyen | `trader/`, `market_v20/paper_runtime.py`, `paper_stream.py` / `paper_service.py` | Plusieurs robots et deux cockpits opérationnels concurrents. | **Corrigé dans `final/consolidated`** (revue propriétaire avant `main`) | `trader/` devient le seul runtime du pilote `local_v20`. Exécution bid/ask intégrée au même portefeuille/Store, synthétique seulement ; références conservées sous profils explicites. Cockpit principal par défaut, écran V20 renommé référence. Voir [UNIFIED-PAPER.md](UNIFIED-PAPER.md). |
| BUG-010 | Mineur | `CLAUDE.md`, `AGENTS.md`, `README.md` | ~20 mandats historiques empilés désignant chacun une branche « courante » différente. Risque de confusion pour humains et agents. | **Corrigé** | En-tête unique pointant vers `docs/final-acceptance/` ajouté (ce commit). Historique conservé. |
| BUG-011 | Mineur | `market_v20/tournament.py` | Budgets d'entrée fixes : l'exposition marquée peut dépasser le budget entre deux ouvertures ; arrêt de drawdown exécuté à l'ouverture suivante, sans garantie de prix. | Accepté (documenté dans `limitations`) | À conserver visible dans les rapports. |
| BUG-012 | Mineur | `quant_studio/history.py`, `market_data.py` | Adaptateurs CCXT publics (lecture OHLCV seulement) présents mais désactivés par défaut ; aucune création d'ordre. | Conforme | Vérifié par recherche : aucune référence `create_order`, `AddOrder`, `/0/private`. |

## Corrections de consolidation — 2026-12-07

| ID | Criticité | Anomalie | Correction / preuve |
|---|---|---|---|
| BUG-013 | Majeur | La référence de perte quotidienne était créée après la première clôture du jour et masquait sa perte. | `begin_day` capture l’équité avant les nouveaux prix/frais ; référence conservée à la reprise. `tests_trader/test_daily_risk.py`. |
| BUG-014 | Majeur | Une commande pouvait être acquittée avant le commit des effets ; l’état mémoire survivait à un échec SQLite. | Acquittements, état, journal, snapshots, rapports et métadonnées initiales atomiques ; rollback mémoire. Injection de panne tardive dans `test_store_safety.py` et `test_engine_quotes.py`. |
| BUG-015 | Majeur | Deux processus pouvaient écrire le portefeuille de la même session. | Verrou exclusif Linux, contrôle du curseur attendu ; connexions de commande indépendantes toujours autorisées. Refus des références actives dans le lanceur. |
| BUG-016 | Mineur (poste de test) | `tests_closure/test_segments.py::test_one_socket_across_rotation` échoue sur le poste WSL du propriétaire depuis le 2026-12-08, aussi sur `0be735f`. | Écritures forcées de 0,5 à 0,7 s : la protection d'écart d'horloge (> 2 s) coupe la capture comme prévu. Code non modifié ; test non contourné. À confirmer en CI. |

## Points vérifiés sans anomalie

- Causalité V20 : signaux calculés sur les bougies **clôturées** `i-n-1 … i-1`, exécution à l'ouverture `i` (`rules.build`, test `test_causality` + perturbation du futur sans effet sur la sélection).
- Séparation développement / forward : sélection gelée avant tout calcul sur la période forward (`run`).
- Comptabilité du portefeuille partagé V12 : `cash + valeur marquée = 10 000 + réalisé + latent`, vérifié à chaque pas avec `Decimal` précision 50 ; réservations ≤ cash ; propriété unique par marché ; ordre consommé une seule fois (`pending` remis à `None` avant exécution).
- Moteur papier V2 (`paper_engine.py`) : signal à la clôture, exécution à l'ouverture suivante, frais et slippage aux deux jambes.
- Toutes les routes `/api/*` passent par `Depends(auth)` (routeurs avec `dependencies=[Depends(auth)]`). Pas de route d'ordre réel.
- Aucun secret, `.env`, fichier de données de marché ou Parquet dans l'historique Git ; `.env.example` ne contient que des valeurs vides.
- `npm audit --omit=dev` : 0 vulnérabilité ; build Vite OK.
