# Résultats de backtest

## Résultats sur données réelles

**Aucun.** Aucune donnée de marché réelle n'a été acquise (autorisation Kraken non obtenue, voir DATA-RIGHTS.md). Aucun chiffre de rentabilité ne peut donc être publié. Les résultats sur données réelles, lorsqu'ils existeront, resteront dans le stockage privé hors dépôt ; ce fichier n'en publiera qu'un résumé autorisé (plan, hash, statut de la porte).

## Résultats synthétiques (vérification logicielle uniquement — ne mesurent aucune rentabilité)

Commande : `python -m scripts.benchmark_tournament_v20` (commit `9bd76bb`, Windows, Python 3.12).

| Fixture | Candidats dév. | Bots sélectionnés | Porte ensemble | Exécution autorisée |
|---|---|---|---|---|
| `mixed_fixture` (chemins fictifs sinusoïdaux) | 120 | 0 | rejected | false |
| `engineered_effect_fixture` (effet artificiel connu) | 120 | 2 | rejected | false |

Interprétation : sur des chemins sans effet, aucun bot n'est sélectionné (le système reste en liquidités) ; sur un effet artificiel connu, la chaîne de sélection fonctionne mais la porte statistique rejette (échantillon trop court, correction des tests multiples). C'est le comportement attendu.

## Protocole pour la première campagne réelle

| Élément | Valeur |
|---|---|
| Actifs | BTC/EUR, ETH/EUR, même venue (Kraken) |
| Intervalles | 1440 puis 60 min (1 / 5 / 15 min après moteur tolérant aux lacunes) |
| Fenêtre proposée | échauffement 2022-01-01 ; développement 2022-03-01 → 2024-12-31 ; forward 2025-01-01 → 2026-09-30 |
| Coûts | 80 bps taker + 5 bps slippage par côté (Kraken Pro, grille publique 2026-12-07) ; stress 160 + 10 |
| Comparateurs | liquidités, buy-and-hold même coûts |
| Métriques | rendement net, drawdown, ordres, frais, slippage, Sharpe, Sortino, profit factor, taux de réussite, espérance, régimes |
| Inférence | HAC lags 5/10/20, Bonferroni sur essais antérieurs + 120 + 11 + essais planifiés |
| Holdout | La période forward d'une campagne devient **exposée** dès sa lecture ; un vrai holdout exige une nouvelle fenêtre future (observation papier 90–180 j) |
