# Manuel d'utilisation

> Tout est **fictif** : 10 000 € virtuels, aucun argent réel, aucun levier, aucun ordre envoyé à une plateforme. Les écrans indiquent toujours si une donnée est synthétique, historique ou simulée.

## 1. Démarrer

Voir DEPLOYMENT.md §1, puis ouvrir http://127.0.0.1:8000 (utilisateur `research`).

## 2. Terminal

| Section | Usage |
|---|---|
| Marché | Graphique d'un jeu de données (démo synthétique ou historique importé) |
| Stratégies | Construire une règle d'entrée/sortie déclarative, lancer un backtest ou un walk-forward |
| Résultats / Classement | Rendement, drawdown, frais, comparaison buy-and-hold ; classement **descriptif** |
| Journal | 50 dernières recherches enregistrées |
| Centre de contrôle | Paper Desk, Warehouse, IA, Scanner, Scalping, Day trading, Bots, Exécution, Recherche, Temps réel (synthétique), Sécurité |

## 3. Alpha Tournament (CLI, machine privée)

```
# 1. Préparer les données autorisées (hors dépôt)
python -m market_v20.prepare_kraken --mode archive --interval 1440 \
  --from-day 2022-01-01 --end-day 2026-10-01 --btc-file ~/raw/XBTEUR_1440.csv --eth-file ~/raw/ETHEUR_1440.csv \
  --permission-file ~/sklubs-private/kraken-permission.pdf --output-dir ~/sklubs-private/inputs-1d --confirm-authorized

# 2. Figer le plan (imprime son identifiant)
python -m market_v20 plan --review-btc ~/sklubs-private/inputs-1d/BTC.json --review-eth ~/sklubs-private/inputs-1d/ETH.json \
  --interval 1440 --start <epoch 2022-03-01> --split <epoch 2025-01-01> --end <epoch 2026-10-01> --prior-trials 120 \
  --fee-bps 80 --slippage-bps 5 --cost-reference "Kraken Pro grille publique 2026-12-07" --output ~/sklubs-private/plan-1d.json

# 3. Exécuter (après relecture du plan)
python -m market_v20 run --plan ~/sklubs-private/plan-1d.json --approved-id <id> \
  --btc ~/sklubs-private/inputs-1d/BTC.csv --eth ~/sklubs-private/inputs-1d/ETH.csv --output ~/sklubs-private/result-1d.json --confirm-reviewed
```

Lire le résultat : `development` (120 variantes), `selected` (≤ 1 par bot), `forward_selected_only` (descriptif), `ensemble.gate.status` (`rejected` ou `independent_review_required` — jamais « approuvé »), `metrics` (Sharpe, Sortino, profit factor, taux de réussite, espérance). **Chaque nouvelle campagne augmente `--prior-trials`.**

## 4. Rapports

```
python -m reporting --snapshots ~/sklubs-private/ledger.jsonl --kind daily --day 2026-12-07 --output ~/sklubs-private/reports
```

Produit `daily-2026-12-07.json` et `.md`. Statut `no_data`, `partial`, `stale` ou `complete`. Un champ « not available » signifie **donnée absente**, pas 0 €.

## 4bis. Robot trader autonome (papier, machine privée)

Capital fictif 10 000 €, capital réel 0 €, aucun ordre envoyé. Base et rapports **hors dépôt**.

```bash
# démonstration synthétique
python -m trader run --db ~/sklubs/trader.db --synthetic demo-effect --reports-dir ~/sklubs/reports
# données revues (coûts obligatoires)
python -m trader run --db ~/sklubs/trader.db --btc BTC.csv --eth ETH.csv --review-btc r1.json --review-eth r2.json   --interval 1440 --fee-bps 26 --slippage-bps 5 --cost-reference "grille publique" --confirm-reviewed --follow 3600
python -m trader status --db ~/sklubs/trader.db
python -m trader kill --db ~/sklubs/trader.db          # arrêt d'urgence (aussi depuis le terminal)
python -m trader resume --db ~/sklubs/trader.db --confirm
python -m trader approve-learning --db ~/sklubs/trader.db
```

Chaque décision (achat, vente, conserver, abstention) est journalisée avec son motif, le régime de marché, la volatilité, la preuve in-sample de la variante, le montant et la perte maximale ; le gain attendu reste « non calibré ». `python -m trader journal --db … --decisions` les affiche ; `python -m trader report --db … --kind weekly|monthly` affiche les rapports hebdomadaires et mensuels.

Protections automatiques : arrêt d'urgence, arrêt à 10 % de drawdown, perte journalière 3 %, quarantaine d'un bot après 3 pertes, plafonds 60 % / 30 % par actif, 45 % cumulés si BTC et ETH sont corrélés (≥ 0,8), refus si la volatilité récente dépasse 2,5× sa référence, refus si la variante a perdu dans le régime actuel, refus après un trou de données ou une news de sécurité, journalisation d'un flux en retard en mode `--follow`.

Scanner d'opportunités (bougies clôturées) : chute ou hausse brutale (≥ 2,5 écarts-types), cassure du plus haut/bas 20 bougies, pic de volume (≥ 2,5× la médiane). Chaque détection est journalisée avec la réponse du robot : achat fictif, refus (motif) ou aucune stratégie ne confirme. Une détection n'est jamais un achat automatique.

Fonctionnement sans surveillance (après approbation, sur machine privée) : `compose.trader.yaml` (conteneur sans réseau, lecture seule) ou `deploy/sklubs-trader.service` (systemd, `PrivateNetwork=yes`). Le robot relit toutes les 15 min les fichiers revus qu'un collecteur autorisé complète ; il ne télécharge rien. Rapports quotidiens, hebdomadaires (dimanche) et mensuels écrits dans le dossier de rapports privé.

Exécution papier : par défaut à l'ouverture de la barre suivante. Avec `--fill-model quote --quotes QUOTES.json` (fichier local revu, liste `{"bar_ts","observed_s","BTC":{"bid","ask","bid_qty","ask_qty"},"ETH":{…}}`), le robot n'achète qu'au prix demandé et ne vend qu'au prix offert, observés après la décision et depuis moins de `--max-quote-age` secondes (120 par défaut), dans la limite de la quantité affichée partagée par tous les bots. Sans prix récent : aucun achat, et une sortie est reportée à la barre suivante (jamais d'exécution inventée). `--quotes synthetic` n'existe que pour la démonstration synthétique.

Moteur unique : `trader/` est le seul robot papier. `market_v20/paper_runtime.py` et `market_v20/paper_stream.py` restent des implémentations de référence testées (onglet **Autonomous Trader V20**) ; elles ne sont plus le runtime.

Terminal : définir `TRADER_DB` puis ouvrir l'onglet **Autonomous Trader**. Une session ne mélange jamais synthétique et données réelles.

## 5. Règles

Ne jamais : commiter des données ou résultats réels ; réutiliser une période déjà lue comme holdout ; relever les limites de risque pour « faire trader » un bot ; présenter un backtest comme une preuve de rentabilité.
