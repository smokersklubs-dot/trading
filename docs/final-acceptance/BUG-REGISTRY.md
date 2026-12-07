# Registre des anomalies — SKLUBS QUANT OS

Branche `final/acceptance-audit`, base `v20/alpha-tournament` @ `2a84f1f`. Audit du 2026-12-07.
Criticité : **Critique** (perte de capital fictif, faux résultat, faille exploitable) · **Majeur** (exigence non remplie) · **Moyen** · **Mineur**.

| ID | Criticité | Module | Anomalie | Statut | Correction / preuve |
|---|---|---|---|---|---|
| BUG-001 | Majeur | `market_v20/tournament.py` | Sharpe, Sortino, profit factor, taux de réussite, espérance et P&L par aller-retour absents des résultats du tournoi (exigés §6). | **Corrigé** | Commit `9bd76bb` : fonction `performance()`, champ `metrics` dans chaque simulation. Valeurs indéfinies = `None`, jamais 0 ni infini. Test `tests_v20/test_metrics.py` (3 tests) : le P&L des allers-retours se réconcilie avec l'équité finale. |
| BUG-002 | Majeur | (absent) | Aucun rapport quotidien / hebdomadaire / mensuel. | **Corrigé (moteur)** | Commit `6118bbb` : paquet `reporting/`. Absence de données → `None` + raison, jamais 0 €. Refus des sources mélangées / non étiquetées / non chronologiques / cash négatif. Test d'intégration réconcilié avec le portefeuille partagé V12. 6 tests `tests_reporting/`. Planification automatique (cron) non installée : nécessite le serveur cible. |
| BUG-003 | Majeur | `terminal/`, `quant_studio/*_api.py` | V17–V20 (Market Intelligence, Alpha Discovery, Real Market Research, Alpha Tournament) et le reporting ne sont accessibles qu'en CLI ; aucune route API ni écran dans le terminal. | Ouvert | Prochaine étape : routes API lecture seule sur des résultats privés hors dépôt + écran « Alpha Tournament ». |
| BUG-004 | Majeur | `quant_studio/multi_bot_v12.py` | Le superviseur des bots consomme des intentions **scriptées synthétiques** (`fixture_signal`), pas les 120 variantes V20. Le portefeuille partagé n'est donc relié à aucune stratégie réelle. | Ouvert (documenté dans le code) | Pont V20 → V12 à construire, uniquement après une campagne V20 sur données réelles autorisées. |
| BUG-005 | Critique (HFT seulement) | HftBacktest natif | Défaut amont de comptabilisation des exécutions partielles (issue nkaz001/hftbacktest#316, PR #323 non fusionnée). Position locale 0,6 au lieu de 1,0. | **Quarantaine maintenue** | Hors runtime terminal/worker/paper (V16). Ne pas lever avant correction amont vérifiée. |
| BUG-006 | Moyen | `market_v20/data.py` | Les archives Kraken OHLCVT omettent les intervalles sans transaction ; le chargeur rejette (à juste titre) toute lacune → 1 min / 5 min pratiquement inutilisables. | Ouvert (comportement voulu) | Ne pas combler artificiellement. Il faut un moteur tolérant aux lacunes (signal invalidé, pas d'exécution sur barre absente). Commencer en 1 j / 1 h. |
| BUG-007 | Moyen | `quant_studio/security_f08.py` | `AuthFailures` est un compteur global : 8 échecs/min bloquent aussi l'opérateur légitime (déni de service de connexion). | Accepté (risque résiduel) | Mitigé par l'écoute `127.0.0.1` seulement. En déploiement : accès via VPN/tunnel privé, jamais exposé publiquement. |
| BUG-008 | Mineur | V8–V17, closure | Utilisation de `fcntl`, `fsync` de répertoire, liens symboliques → suites en échec sous Windows natif (24 erreurs d'import / OSError). | Accepté | Plateforme cible Linux. 233/233 tests OK sous Linux (WSL Ubuntu, Python 3.12). Documenté dans DEPLOYMENT.md. |
| BUG-009 | Mineur | `market_v20/prepare_kraken.py` | L'API REST OHLC Kraken ne renvoie que les 720 dernières bougies : mode `daily-api` limité à ~2 ans en journalier, horaire impossible par l'API. | Accepté (garde-fou présent : 719 bougies max, échec fermé) | Utiliser les archives officielles pour l'historique long, après autorisation écrite. |
| BUG-010 | Mineur | `CLAUDE.md`, `AGENTS.md`, `README.md` | ~20 mandats historiques empilés désignant chacun une branche « courante » différente. Risque de confusion pour humains et agents. | **Corrigé** | En-tête unique pointant vers `docs/final-acceptance/` ajouté (ce commit). Historique conservé. |
| BUG-011 | Mineur | `market_v20/tournament.py` | Budgets d'entrée fixes : l'exposition marquée peut dépasser le budget entre deux ouvertures ; arrêt de drawdown exécuté à l'ouverture suivante, sans garantie de prix. | Accepté (documenté dans `limitations`) | À conserver visible dans les rapports. |
| BUG-012 | Mineur | `quant_studio/history.py`, `market_data.py` | Adaptateurs CCXT publics (lecture OHLCV seulement) présents mais désactivés par défaut ; aucune création d'ordre. | Conforme | Vérifié par recherche : aucune référence `create_order`, `AddOrder`, `/0/private`. |

## Points vérifiés sans anomalie

- Causalité V20 : signaux calculés sur les bougies **clôturées** `i-n-1 … i-1`, exécution à l'ouverture `i` (`rules.build`, test `test_causality` + perturbation du futur sans effet sur la sélection).
- Séparation développement / forward : sélection gelée avant tout calcul sur la période forward (`run`).
- Comptabilité du portefeuille partagé V12 : `cash + valeur marquée = 10 000 + réalisé + latent`, vérifié à chaque pas avec `Decimal` précision 50 ; réservations ≤ cash ; propriété unique par marché ; ordre consommé une seule fois (`pending` remis à `None` avant exécution).
- Moteur papier V2 (`paper_engine.py`) : signal à la clôture, exécution à l'ouverture suivante, frais et slippage aux deux jambes.
- Toutes les routes `/api/*` passent par `Depends(auth)` (routeurs avec `dependencies=[Depends(auth)]`). Pas de route d'ordre réel.
- Aucun secret, `.env`, fichier de données de marché ou Parquet dans l'historique Git ; `.env.example` ne contient que des valeurs vides.
- `npm audit --omit=dev` : 0 vulnérabilité ; build Vite OK.
