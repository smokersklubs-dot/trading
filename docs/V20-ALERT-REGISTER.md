# V20 : registre des alertes

Analyse et alerte uniquement (décision du propriétaire du 15 décembre 2026). Ce module n'envoie, ne dimensionne et ne simule aucun ordre. Il n'a aucun lien avec le robot `trader/` ni avec une plateforme.

## À quoi il sert

Les campagnes sur l'historique n'ont validé aucune stratégie. La seule preuve qui manque, et qu'on ne peut pas fabriquer avec l'historique, est le comportement des signaux sur des prix futurs. Le registre :

1. enregistre chaque signal d'entrée au moment où il apparaît, à partir de bougies terminées seulement ;
2. le note plus tard, 1, 3, 5 et 10 bougies après, sur des prix que personne ne connaissait ;
3. produit un bulletin par règle et par horizon.

## Règles de notation

- Prix d'entrée : l'ouverture de la bougie qui suit le signal.
- Stop estimé : sous l'entrée, à la distance du profil de risque (voir `CAMPAIGN-2-PREREGISTRATION.md`).
- **Touché** : la clôture à l'horizon dépasse l'entrée de plus que le coût aller-retour (0,30 %), sans que le stop ait été touché.
- **Raté** : le stop a été touché, ou la clôture est sous l'entrée de plus que le coût.
- **Neutre** : entre les deux.
- **Impossible à évaluer** : bougie manquante, trou ou horizon pas encore atteint, avec la raison. Jamais un rendement de zéro.
- Une note écrite n'est jamais réécrite. Les fichiers sont en ajout seul.
- Un taux de réussite calculé sur moins de 30 notes est marqué « non concluant ».
- Anti-répétition : pas de nouvelle alerte pour la même règle et la même paire tant que la précédente a moins de 10 bougies.

## Liste d'observation

La liste (`watchlist`) désigne les règles à observer et le profil de risque. Elle peut être tirée d'un résultat de tournoi (`from_result`). **Ce n'est pas une promotion** : chaque alerte et chaque bulletin portent `validated: false`.

## Utilisation (machine privée, hors CI)

    python -m market_v20.alerts --watchlist /private/watchlist.json --review-btc /private/BTC.json --review-eth /private/ETH.json --btc /private/BTC.csv --eth /private/ETH.csv --register /private/register --confirm-reviewed

- Les fichiers de bougies sont les fichiers privés revus et épinglés par hash, comme pour le tournoi.
- Le dossier du registre doit exister, hors du dépôt. Il contient `alerts.jsonl` et `outcomes.jsonl`.
- Chaque passage note d'abord ce qui peut l'être, puis enregistre les nouvelles alertes. Relancer deux fois ne duplique rien.

## Ce qui n'est pas fait

- Aucune source de prix quotidienne n'est branchée : l'alimentation en bougies récentes demande une source autorisée et l'accord du propriétaire.
- Aucun envoi de notification (e-mail, téléphone). L'alerte est écrite dans le registre et affichée par la commande.
- Pas encore d'affichage dans le cockpit.
