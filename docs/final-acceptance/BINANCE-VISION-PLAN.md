# Binance Vision : vérification des conditions et plan d'intégration

Statut : **étape 1 faite (code et tests, sans téléchargement)**. Le propriétaire a accepté le cadre non commercial le 2026-12-15. Rien n'a été téléchargé, aucune donnée n'est dans le dépôt.

Étape 1 livrée :
- `market_v20/prepare_binance_vision.py` : sous-commandes `month` et `assemble`. Refuse de tourner en CI et sans `--confirm-authorized`.
- La fiche de revue doit contenir les 4 décisions du propriétaire à `true`, plus le hash du PDF des conditions et celui de la preuve de décision.
- `tests_v20/test_prepare_binance_vision.py` : 10 tests sur faux zip, dont un test qui interdit toute référence à Binance dans `trader/`, `quant_studio/trader_api.py`, `compose.trader.yaml` et `market_v20/paper_*.py`.

Exemple pour l'étape 2, à lancer seulement après autorisation, sur la machine privée :

    python -m market_v20.prepare_binance_vision --review /private/bv-review.json --permission-file /private/owner-decision.txt --terms-file /private/Binance_Vision-Terms_of_Use.pdf --approved-id HASH --root /private/bv-archive --confirm-authorized month --month 2025-08
Vérifié le 2026-12-15. Aucun contact avec Kraken, aucune dépense.

## 1. Conditions vérifiées

Sources lues :
- `TERMS_AND_CONDITIONS.md` du dépôt `binance/binance-public-data`.
- Le PDF officiel `https://data.binance.vision/Binance_Vision-Terms_of_Use.pdf`.

Les deux textes sont identiques : « Binance Vision Dataset Terms », version 1.0, mise à jour du 26 août 2026. Le fournisseur est NEST EXCHANGE LIMITED (ADGM, Abou Dhabi).

| Point | Ce que disent les conditions (§) | Conséquence pour le projet |
|---|---|---|
| Prix | Accès gratuit (§2.3). | Compatible avec la règle « aucun abonnement payant ». |
| Licence des données | CC BY-NC-SA 4.0, plus ces conditions. La règle la plus stricte s'applique (§3.1–3.3). La licence MIT du dépôt couvre le code, pas les données. | Les données ne sont pas libres d'usage. |
| Usage autorisé | Recherche académique, projets éducatifs non monétisés, **backtest historique algorithmique pour une recherche personnelle hors production**, évaluations open source non commerciales (§4.1). | Les backtests privés des 120 variantes entrent dans ce cadre. |
| Interdit | Exécution de trading propriétaire en direct, génération automatique d'ordres commerciaux, vente de signaux (§4.2). Intégration dans des produits financiers ou des plateformes commerciales de robots (§4.4). | Les données Binance ne doivent **jamais alimenter un robot réel**. Le robot `trader/` reste sur données synthétiques. |
| Résultats dérivés | Graphiques, modèles et indicateurs dérivés sont aussi régis par ces conditions (§2.4). Toute œuvre dérivée redistribuée doit citer Binance Vision et rester sous CC BY-NC-SA 4.0 (§4.5). | Aucun résultat chiffré ni graphique tiré de ces données dans le dépôt public. Les rapports restent privés. |
| Usage commercial | Exclu, sauf licence écrite (§3.4, §6.1, contact `data.licensing@binance.com`). | Une stratégie trouvée sur ces données ne passe pas en argent réel sans licence commerciale, ou sans être revalidée sur une autre source autorisée. |
| Accès automatisé | Respecter les limites de débit. Pas de scraping ni de contournement (§7.1–7.3). | Téléchargement en série, lent, avec arrêt à la première erreur. |
| Marque | Ne pas laisser entendre que Binance soutient le projet (§8.2–8.3). | Pas de logo, pas de mention promotionnelle. |
| Modifications | Les conditions peuvent changer à tout moment. Les données déjà téléchargées restent régies par la version en vigueur au moment du téléchargement (§1.4). | Garder en privé une copie du PDF, son SHA256 et la date de téléchargement. |
| Garantie | Données fournies « en l'état », sans garantie d'exactitude ni de complétude (§10). | Les contrôles de qualité du projet restent obligatoires. |

**Non vérifié :** les conditions générales de Binance (§1.2 y renvoie), notamment les restrictions géographiques (France/UE) et la question de savoir si un compte est nécessaire. La page n'a pas pu être lue automatiquement. Le propriétaire doit la lire avant d'autoriser le premier téléchargement.

**Cohérence avec le dépôt :**
- `market_v17/sources.py` classe déjà Binance Vision en `restricted_not_enabled`.
- `V20-FIRST-AUTHORIZED-HISTORY.md` signale déjà la restriction commerciale.
- Ce plan ne change pas ces statuts tant que le propriétaire n'a pas décidé.

## 2. Pourquoi Binance Vision en direct plutôt que CryptoHFTData

| | Binance Vision (bougies mensuelles) | CryptoHFTData (prévu jusqu'ici) |
|---|---|---|
| Fichiers pour 365 jours × 2 paires | ~24 zip + 24 `.CHECKSUM` | 17 520 fichiers horaires, environ 10 h de téléchargement |
| Base de temps | Bougies officielles de la plateforme (heure d'exécution) | Bougies reconstruites à l'heure de réception |
| Intégrité | Fichier `.CHECKSUM` SHA256 fourni pour chaque zip | Contrôles du projet uniquement |
| Droits | Conditions directes et lisibles (ci-dessus) | Droits du fournisseur, plus droits Binance en amont à vérifier |

## 3. Plan d'intégration (aucune étape exécutée)

**Étape 0. Décisions du propriétaire** (voir §4). Rien ne démarre sans elles.

**Étape 1. Code, dans une PR courte depuis `main`, sans téléchargement en CI.**
- Nouveau module `market_v20/prepare_binance_vision.py`, sur le modèle de `prepare_cryptohft.py`.
  - Réservé au poste local de l'opérateur. Endpoint HTTPS fixe `data.binance.vision`, sans identifiants ni redirection.
  - Fichiers mensuels `data/spot/monthly/klines/{BTCEUR,ETHEUR}/{1h,1d}/…zip`.
  - Le fichier `.CHECKSUM` est vérifié avant toute lecture. Le traitement s'arrête à la première erreur ou au premier HTTP 429.
- Fiche de revue `v20-binance-vision-review-1`. Champs :
  - fournisseur, paires, intervalle, fenêtre ;
  - `scope: private_offline_research` ;
  - `terms_version: 1.0 / 2026-08-26` et SHA256 du PDF des conditions ;
  - `cost_eur: 0` ;
  - `noncommercial_accepted`, `no_live_use_accepted`, `geography_reviewed` : passés à `true` **uniquement** après la décision du propriétaire ;
  - hash de la fiche figé avec `market_v18.alpha.digest`.
- Conversion vers le CSV canonique lu par `market_v20/data.py` (`timestamp,open,high,low,close,volume`, en secondes UTC).
  - Gérer les horodatages en millisecondes et en microsecondes : Binance passe aux microsecondes à partir du 2025-01-01.
  - Refuser tout trou, tout doublon et toute bougie à volume nul. Aucun remplissage synthétique.
- La fiche `load()` est générée avec :
  - `venue: binance_spot`, `quote: EUR`, `source: Binance Vision spot klines` ;
  - `permission_ref` = version des conditions + hash de la preuve privée.
- Tests uniquement sur un faux zip synthétique (fixture), comme pour CryptoHFTData. Le test vérifie aussi que le module ne s'exécute pas en CI.
- Un test interdit tout chemin de données Binance dans `trader/` et dans la configuration du paper trading.

**Étape 2. Premier échantillon, sur la machine privée de l'opérateur, après autorisation.**
- Un seul mois, 2 paires, 1 intervalle : 2 zip et 2 checksums.
- Vérifier que `BTCEUR` et `ETHEUR` existent sur toute la fenêtre. Les paires en EUR sont exigées (règle V19). Leur disponibilité n'est pas encore vérifiée.
- Mesurer le poids, la durée et les trous éventuels. Archiver en privé les zip bruts, leurs hashes et la date.

**Étape 3. Campagne complète, après revue de l'échantillon.**
- Fenêtre déjà prédéclarée : données du 2025-08-01 au 2026-07-31 ; développement du 2025-10-01 au 2025-12-31 ; période de test (forward) du 2026-01-01 au 2026-07-31.
- Horodater l'expérience avant de regarder les résultats.
- Compter tous les essais antérieurs dans la correction pour tests multiples.
- Aucun raccourcissement ni rééchantillonnage pour améliorer un résultat.

**Étape 4. Backtest des 120 variantes.**
- Tournoi V20 hors ligne sur les fichiers privés.
- Rapport privé, hors Git. Le dépôt public ne reçoit qu'une mention qualitative (« campagne exécutée, rapport privé »), sans chiffres dérivés.

**Ce qui reste interdit dans tous les cas :**
- brancher Binance sur le robot `trader/` ou sur un flux temps réel ;
- utiliser ces données pour de l'argent réel ;
- publier des données ou des résultats dérivés dans le dépôt public ;
- contacter Kraken.

## 4. Décisions demandées au propriétaire

1. Accepter le cadre **CC BY-NC-SA 4.0, recherche personnelle hors production** : backtests privés seulement, jamais de trading réel sur ces données sans licence commerciale.
2. Lire les conditions générales de Binance (pays, compte) et confirmer que la France n'est pas exclue pour ce téléchargement public.
3. Autoriser l'étape 1 (code et tests, sans téléchargement).
4. Plus tard, et séparément : autoriser l'étape 2 (un mois d'échantillon) et désigner le dossier privé de stockage (mode 0700, hors dépôt).

Option : écrire à `data.licensing@binance.com` pour confirmer que le cadre « recherche personnelle » couvre bien ce projet. Seul le propriétaire peut envoyer ce message.
