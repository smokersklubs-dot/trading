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

## 3. Campagne Alpha Tournament sur historiques autorisés

Le moteur existant `python -m market_v20 plan` / `run` reste utilisable.
La campagne actuelle attend la résolution traçable du contrôle de continuité
sur la première journée ; conserver les originaux, la période et le validateur.
Terminer ensuite les 48 partitions et les deux actifs avant d’acquérir l’année.

Le registre des essais antérieurs et le scénario de coûts ne sont pas établis.
Le nombre **120 désigne les variantes de cette campagne**, pas un registre complet
des recherches précédentes. Aucun tarif ou glissement de marché réel n’est
présumé. Figer le plan avec ces preuves, la séparation développement/forward et
les critères de robustesse avant de consulter le classement.

Les métriques du tournoi et son statut de gate doivent être interprétés selon
ce protocole ; une sélection en développement ou un résultat synthétique ne
constitue pas une validation financière.

## 4. Rapports

```
python -m reporting --snapshots ~/sklubs-private/ledger.jsonl --kind daily --day 2026-12-07 --output ~/sklubs-private/reports
```

Produit `daily-2026-12-07.json` et `.md`. Statut `no_data`, `partial`, `stale` ou `complete`. Un champ « not available » signifie **donnée absente**, pas 0 €.

## 4bis. Robot trader autonome unique (papier, machine privée)

Capital fictif 10 000 €, capital réel 0 €, aucun ordre envoyé. Base et rapports **hors dépôt**.

```bash
# démonstration synthétique
python -m trader run --db ~/sklubs/trader-demo.db --synthetic demo-effect --execution-mode bid_ask_fixture --reports-dir ~/sklubs/reports
# données revues (coûts obligatoires)
python -m trader run --db ~/sklubs/trader-reviewed.db --btc ~/sklubs-private/inputs/BTC.csv --eth ~/sklubs-private/inputs/ETH.csv --review-btc ~/sklubs-private/inputs/BTC.json --review-eth ~/sklubs-private/inputs/ETH.json \
  --interval 1440 --fee-bps "${FEE_BPS:?Frais à documenter}" --slippage-bps "${SLIPPAGE_BPS:?Glissement à documenter}" \
  --cost-reference "${COST_REFERENCE:?Référence de coûts requise}" --confirm-reviewed --follow 3600
python -m trader status --db ~/sklubs/trader-demo.db
python -m trader kill --db ~/sklubs/trader-demo.db          # arrêt d'urgence (aussi depuis le terminal)
python -m trader resume --db ~/sklubs/trader-demo.db --confirm
python -m trader approve-learning --db ~/sklubs/trader-demo.db
```

Chaque décision (achat, vente, conserver, abstention) est journalisée avec son motif, le régime de marché, la volatilité, la preuve in-sample de la variante, le montant et la perte maximale ; le gain attendu reste « non calibré ». `python -m trader journal --db … --decisions` les affiche ; `python -m trader report --db … --kind weekly|monthly` affiche les rapports hebdomadaires et mensuels.

Protections automatiques : arrêt d'urgence, arrêt à 10 % de drawdown, perte journalière 3 %, quarantaine d'un bot après 3 pertes, plafonds 60 % / 30 % par actif, 45 % cumulés si BTC et ETH sont corrélés (≥ 0,8), refus si la volatilité récente dépasse 2,5× sa référence, refus si la variante a perdu dans le régime actuel, refus après un trou de données ou une news de sécurité, journalisation d'un flux en retard en mode `--follow`.

Scanner d'opportunités (bougies clôturées) : chute ou hausse brutale (≥ 2,5 écarts-types), cassure du plus haut/bas 20 bougies, pic de volume (≥ 2,5× la médiane). Chaque détection est journalisée avec la réponse du robot : achat fictif, refus (motif) ou aucune stratégie ne confirme. Une détection n'est jamais un achat automatique.

Fonctionnement sans surveillance (après approbation, sur machine privée) : `compose.trader.yaml` (conteneur sans réseau, lecture seule) ou `deploy/sklubs-trader.service` (systemd, `PrivateNetwork=yes`). Le robot relit toutes les 15 min les fichiers revus qu'un collecteur autorisé complète ; il ne télécharge rien. Rapports quotidiens, hebdomadaires (dimanche) et mensuels écrits dans le dossier de rapports privé.

Terminal : **Autonomous Trader** est le cockpit par défaut. Le pilote `local_v20` définit `TRADER_DB` sur la base unique du robot. Une session ne mélange jamais les sources ou les modèles d’exécution. « Référence d’exécution V20 » conserve le lecteur de l’ancien service pour ses tests séparés. Voir [UNIFIED-PAPER.md](UNIFIED-PAPER.md).

## 5. Règles

Ne jamais : commiter des données ou résultats réels ; réutiliser une période déjà lue comme holdout ; relever les limites de risque pour « faire trader » un bot ; présenter un backtest comme une preuve de rentabilité.
