# Droits sur les données

Le dépôt GitHub est **public**. Règles appliquées :

1. Aucune donnée de marché brute, aucun résultat dérivé de données réelles, aucune stratégie propriétaire sensible dans Git. `.gitignore` exclut `history/`, `report*.json`, sauvegardes, clés.
2. Les sorties sur données réelles sont refusées si le chemin est dans le dépôt (`market_v20/__main__.private`, `reporting/__main__.private`).
3. Toute importation exige une fiche de revue avec référence d'autorisation et hash du document d'autorisation (`prepare_kraken` : `--permission-file`, `--confirm-authorized`).
4. Aucune donnée restreinte transmise à un service d'IA externe (Claude, ChatGPT, Codex) sans vérification des droits de transfert.
5. Aucun contournement de paywall, aucun scraping de contenu restreint, aucune API payante.

| Source | Droit de recherche interne | Redistribution | Transfert à une IA externe | Décision |
|---|---|---|---|---|
| Kraken archives / API | À confirmer par écrit | Non présumée | Non | **Bloqué** jusqu'à réponse écrite |
| CryptoHFTData | Oui selon conditions publiées | Interdite | Non vérifié → non | Candidat, couverture à vérifier |
| Fed / SEC / BCE | Accès public ≠ droit de réutilisation général | Citations/métadonnées | Texte public légalement partageable seulement | Candidat |
| F05 académique | Recherche | Non | Non | Exploratoire, exposé |

Stockage privé recommandé pour les preuves restreintes : volume chiffré local ou répertoire `~/sklubs-private/` (permissions 700) sur la machine de recherche et sur le VPS, inclus dans les sauvegardes chiffrées, jamais dans le dépôt.
