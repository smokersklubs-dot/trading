# Audit de 8 dépôts GitHub : ce qu'on récupère pour SKLUBS QUANT OS

Date : 2026-12-15.
Méthode :
- Copie superficielle de chaque dépôt (`git clone --depth 1`) dans un dossier temporaire, hors du projet.
- **Lecture seule** : rien n'a été exécuté, installé ni importé.
- Métadonnées via l'API GitHub.
- Quatre audits parallèles, puis vérification sur notre code des points clés (le tournoi calcule bien en `float`, sans `Decimal`, et exécute au prochain open).

Non vérifié :
- les performances annoncées dans les articles scientifiques ;
- le comportement réel à l'installation ;
- les sous-projets séparés (FinRL-X, Hummingbot API, Condor).

## 1. Verdict en une page

| Dépôt | Licence | État (déc. 2026) | Verdict | Pourquoi |
|---|---|---|---|---|
| **NautilusTrader** | LGPL-3.0 | Très actif. v2.0.0rc11, Python ≥ 3.13 ; v1 stable 1.231 | **Adopter comme moteur de contre-vérification isolé** (environnement séparé, sans réseau) | Meilleur simulateur d'exécution du lot (modèles de remplissage, latence, intra-barre). Notre gestion du risque et nos statistiques restent supérieures. |
| **Hummingbot** | Apache-2.0 | Actif, v2.18.0 | **Référence : réimplémenter 3 idées** | Remplissage en parcourant la profondeur du carnet (VWAP), délai d'exécution, stop qui tient compte des gaps. Télémétrie activée par défaut, Cython, connecteurs : on ne l'installe pas. |
| **OctoBot** | GPL-3.0 (+ sous-paquets LGPL) | Bêta 3.0, Python ≥ 3.13 | **Référence : 2 idées, zéro code** | Un seul chemin de code pour backtest, paper et réel ; batterie de tests par régime de marché. GPL interdit toute copie. Son modèle de remplissage est moins prudent que le nôtre. |
| **TradingAgents** | Apache-2.0 | La branche principale est devenue un outil en ligne de commande TypeScript lié au cloud Tauric. La version Python multi-agents est sur `0.7.x`. | **Référence : 3 idées** | Débat haussier/baissier structuré, rejet par défaut d'une réponse IA illisible (« REVIEW »), outils datés au jour de l'analyse. Aucune protection contre la fuite de connaissances du modèle. |
| **Vibe-Trading** | MIT | Très actif, bêta v0.1.20 | **Référence : 3 idées, ne jamais installer** | Bons outils de validation (tests par permutation, bootstrap, entrées gelées par hash, fiche par exécution). Mais l'agent IA peut **passer des ordres réels** et lancer des commandes shell : l'inverse de nos règles. |
| **FinRL** | MIT | Actif, v0.3.8, « pour étudiants et chercheurs » | **Référence : 1 indicateur + liste d'erreurs à tester** | Exécution optimiste (au même prix de clôture que celui que l'agent vient de voir), remplissage des données manquantes qui mélange les actifs et le futur, une seule courte fenêtre de test. Seul l'indice de turbulence (Mahalanobis) mérite d'être repris. |
| **FinRobot** | Apache-2.0 (+ marques déposées) | Actif, application desktop en alpha | **Référence : 3 idées de gouvernance IA** | Vérification automatique que chaque chiffre cité par l'IA existe vraiment, dates de provenance, registre de résultats tenu après coup. La v0 exécute du code écrit par l'IA directement sur la machine, et ses backtests n'ont ni frais ni slippage. |
| **AI-Trader** | **Aucune licence** (badge MIT trompeur) | Devenu une plateforme sociale de copy-trading | **Rejeter entièrement** | Pas de licence. Fichiers d'instructions distants et « tâches » poussées par le serveur aux agents, donc injection d'instructions prévue par conception. Copy-trading réel. |

## 2. Ce qu'on récupère, par ordre de valeur

Tout est **réimplémenté par nous**, sans copier de code, sauf le point 1, qui utilise Nautilus comme dépendance isolée et non modifiée (autorisé par la LGPL).

| # | Ce qu'on prend | Source | Ce que ça change | Prérequis | Effort |
|---|---|---|---|---|---|
| 1 | **Contre-vérification par un second moteur.** Les variantes gagnantes du tournoi repassent dans Nautilus (environnement Python 3.13 séparé, sans réseau, version figée), sur les bougies Binance Vision privées, avec le même plan gelé. Contrôles : mêmes ordres et horodatages, frais et drawdown dans une tolérance, aucun solde négatif, résultat identique à chaque exécution. | Nautilus | « Classé par notre moteur » devient « confirmé par deux moteurs ». Détecte les bugs du simulateur et les fuites du futur avant toute décision. | Données Binance (étapes 2–3) | M |
| 2 | **Comptabilité en `Decimal` dans le tournoi.** Il calcule en `float` alors que `trader/` utilise `Decimal`. | Nautilus (principe) | Supprime les écarts d'arrondi entre le tournoi et le robot. Les mêmes calculs donnent les mêmes chiffres. | Aucun | M |
| 3 | **Un seul chemin d'exécution** : le tournoi rejoue ses trades via la chaîne du robot (intention, contrôle de risque, exécution) au lieu d'un code séparé. | OctoBot (principe) | Le P&L du backtest vient des mêmes règles que le paper trading. Supprime toute une classe d'écarts. | Point 2 conseillé avant | M–L |
| 4 | **Stop qui tient compte des gaps** : sortie à `min(stop, open de la bougie)` en cas de gap, bougie d'entrée exclue ; **chemin intra-barre** O→H→L→C pour tester stops et objectifs. | Hummingbot, Nautilus | Arrête de surestimer les sorties sur stop. Indispensable si on ajoute stops ou take-profits. | Aucun | S |
| 5 | **Tests de stress supplémentaires** : slippage probabiliste d'un tick (graine fixe), +1 bougie de latence, frais ×2, ordre haut/bas adaptatif. Une variante n'est retenue que si elle passe encore nos seuils. | Nautilus, Hummingbot | Écarte les stratégies qui ne tiennent qu'à une exécution parfaite. | Aucun | S |
| 6 | **Batterie par régime de marché** : chaque variante passe sur des périodes fixées à l'avance (baisse lente ou brutale, range, hausse lente ou brutale, hausse puis baisse). | OctoBot | Montre dans quels marchés une stratégie casse. Couvre le point P1 « Statistiques » de la spec. | Données réelles | S–M |
| 7 | **Traçabilité** : hash de chaque fichier d'entrée et fiche par exécution du tournoi, plus tests par permutation et bootstrap du Sharpe en colonnes supplémentaires. | Vibe-Trading | Toute exécution devient rejouable et vérifiable. Ajoute un contrôle statistique indépendant de nos tests HAC/Bonferroni. | Aucun | S–M |
| 8 | **Garde-fous IA pour le futur RD-Agent** : réponse IA illisible = rejet ; vérification que chaque chiffre cité par l'IA existe ; dates `as_of`/`fetched_at` ; débat haussier/baissier typé (ouvertures à l'aveugle, réfutations, points non résolus) produisant **seulement** une hypothèse JSON à valider par un humain puis par le tournoi, sur des données **postérieures à la date de fin d'entraînement du modèle**, et comptée dans le budget de tests multiples. | TradingAgents, Vibe-Trading, FinRobot | Permet d'utiliser l'IA comme source d'idées sans qu'elle touche aux ordres, ni « triche » avec ce qu'elle a mémorisé. | IA locale (Ollama), RD-Agent non branché | M |
| 9 | **Exécution plus réaliste du robot** : remplissage en parcourant plusieurs niveaux du carnet (VWAP), consommation de la liquidité déjà prise, exécution sur la première cotation après un délai, toujours en tout-ou-rien avec refus si la profondeur manque. Ajout d'un état « réduction seule » et d'un plafond de fréquence d'ordres. | Hummingbot, Nautilus | Le gain de réalisme le plus important pour le paper trading, surtout sur des paires EUR peu liquides. | **Données L2 autorisées** (pas encore disponibles) | M |
| 10 | **Indice de turbulence** (distance de Mahalanobis sur 252 jours passés, causal) comme étiquette de régime ou variante de filtre « risk-off » déclarée à l'avance et comptée comme essai. | FinRL | Un filtre de risque de plus à tester, honnêtement compté. | Données réelles | S |
| 11 | **Liste d'erreurs transformée en tests de non-régression** : pas d'exécution au cours que la stratégie vient de voir, pas de `ffill`/`bfill` entre actifs ni vers le passé, pas d'univers figé au présent, fenêtre de sélection ≠ fenêtre de résultat. | Erreurs relevées dans FinRL et Hummingbot | Empêche que ces fautes classiques entrent un jour dans notre code. | Aucun | S |

## 3. Ce qui est écarté, et pourquoi

Décision du propriétaire (2026-12-15) : l'outil est à usage **strictement personnel**, non vendu. **L'IA ne fait qu'analyser et alerter** sur les bons signaux ; elle ne décide rien et n'agit jamais seule. Rien n'est appliqué sans validation du propriétaire. Le dépôt passera en privé à la fin de la construction.

**A. Écarté pour la sécurité, même en usage personnel (définitif)**
- Aucune sortie d'IA qui arrive jusqu'à `trader/`. Aucun outil d'IA qui passe, modifie ou annule un ordre. L'IA produit des analyses et des alertes, qu'un humain valide.
- Aucun outil qui exécute du code ou des commandes shell écrits par l'IA (Vibe-Trading, FinRobot v0) : une news piégée (injection d'instructions) pourrait agir sur la machine.
- Aucune instruction distante ni « tâche » poussée par un serveur à nos agents (AI-Trader).
- Aucune télémétrie ni synchronisation cloud (Hummingbot, OctoBot cloud, Tauric), aucun planificateur qui dépense des frais d'IA sans accord.

**B. Écarté parce que ça fausse les résultats (définitif)**
- Aucun réglage de paramètres par une IA sur une période historique qu'elle a pu mémoriser (FinRobot).
- Aucune « mémoire de leçons » écrite par l'IA et réinjectée dans les décisions (TradingAgents).
- Aucun chiffre de performance de ces dépôts présenté comme une preuve.

**C. Écarté pour l'instant seulement (réouvrable par décision du propriétaire)**
- Connecteurs de plateformes et modules « live » (Hummingbot en Apache-2.0, ccxt) : bloqués uniquement par la règle actuelle « pas de trading réel, pas de contact Kraken ». Bons candidats le jour où le réel est autorisé.
- Code GPL/LGPL (OctoBot, Nautilus) : librement utilisable pour un usage personnel. Le seul obstacle est le dépôt **public** (publier du code GPL impose la GPL à l'ensemble). Une fois le dépôt privé, ce code pourra être repris directement au lieu d'être réécrit.
- AI-Trader : sans licence, la copie n'est pas autorisée, même en privé. De toute façon, rien d'utile à prendre.

## 4. Ce que ça change pour l'outil, concrètement

**Avant :**
- un seul simulateur (le nôtre), en `float`, avec exécution au prochain open et slippage fixe ;
- backtest et paper trading sur deux chemins de code différents ;
- aucun cadre pour l'IA au-delà de l'isolement.

**Après les points 1 à 7 :**
- deux moteurs indépendants doivent être d'accord ;
- calculs en `Decimal` partout ;
- un seul chemin d'exécution ;
- stops réalistes, stress tests et batterie par régime ;
- chaque exécution est tracée et rejouable.

Les résultats seront donc **plus crédibles et plus difficiles à surestimer**.

**Ce que ça ne change pas :**
- la rentabilité reste inconnue tant que les backtests sur données réelles n'ont pas tourné ;
- deux simulateurs d'accord restent une simulation ;
- aucune de ces briques n'autorise le trading réel.

## 5. Ordre proposé

1. Terminer Binance Vision (étapes 2 et 3), qui conditionne les points 1, 6 et 10.
2. En parallèle, sans données : points 2, 4, 5, 7 et 11 (petits, sans risque).
3. Puis le point 1 (Nautilus), le point 3 (chemin unique), puis le point 6.
4. Plus tard, et séparément : le point 8 (IA) quand RD-Agent sera branché, le point 9 quand des données L2 autorisées existeront.

Chaque point passe par une PR courte depuis `main`, avec tests, et sans déploiement.

## 6. Ajout du 15 décembre 2026 : deux dépôts de plus

| Dépôt | Licence | État | Verdict | Ce qu'on en retient |
|---|---|---|---|---|
| **ZhuLinsen/daily_stock_analysis** | MIT | Très actif (dernier commit le 13 déc.), environ 77 000 étoiles | **Référence : 4 idées, ne pas installer** | Analyse d'actions par IA, avec rapports et alertes poussées. Aucune crypto. Les connecteurs courtiers (Futu, IBKR) ne font que lire le portefeuille : ils ne passent pas d'ordres. |
| **Jakeschincariol/day-trader-skill** | MIT | Dernier commit le 20 oct., environ 12 000 étoiles | **Référence : 3 idées, ne pas installer** | 11 skills Claude pour le day trading d'actions américaines. Aucun ordre sans un « oui » explicite, papier par défaut. Données Yahoo non officielles (droits flous), donc les sources sont écartées. |

**Ce qui correspond directement à notre règle « l'IA analyse et alerte, elle n'agit pas » :**

12. **Registre des alertes et notation après coup** (daily_stock_analysis, `decision_signal_outcome_service`). Chaque alerte est enregistrée avec son prix de référence, puis notée « touché », « raté » ou « neutre » à 1, 3, 5 et 10 jours. Quand une donnée manque, le résultat vaut « impossible à évaluer », avec la raison, jamais zéro. C'est la mesure honnête de la qualité des alertes : à faire avant d'en faire confiance à une. Taille : M.
13. **Anti-spam des alertes** (daily_stock_analysis, `notification_noise`). Suppression des doublons, délai minimal entre deux alertes identiques, heures silencieuses, gravité minimale. Taille : S.
14. **Alerte rétrogradée quand les données sont dégradées** (daily_stock_analysis, `decision_signal_data_quality`). Une donnée en retard, partielle ou de secours fait baisser le niveau de l'alerte au lieu de passer inaperçue. Taille : S.
15. **« Machine à remonter le temps » jointe à chaque alerte** (day-trader-skill, `trader-timemachine`). Pour une alerte avec stop et objectif, on rejoue la suite 10 000 fois à partir des bougies passées du même actif (graine fixe), et on réapplique la même règle sur toutes les séances passées. On affiche les chances « objectif d'abord », « stop d'abord » ou « ni l'un ni l'autre », comparées au seuil de rentabilité 1/(1+R). Un gap qui traverse le stop compte comme −1R, et l'outil dit qu'un vrai remplissage peut être pire. Pour la crypto, ouverte 24 h/24, il faut adapter le tirage « même heure de la journée ». Taille : M.
16. **Plan de sortie et contrôle PASS/BLOCK avant l'alerte** (day-trader-skill, `trader-exit` et `trader-risk`). Le stop et l'objectif sont fixés avant l'entrée, puis vérifiés contre la perte maximale, la limite de perte du jour, le nombre de trades et le rapport gain/risque, avec la raison du refus. Notre robot papier fait déjà la plupart de ces contrôles : il reste à les afficher dans l'alerte. Taille : S.

**Écarté :**
- **Les deux dépôts :** les sources de données (Yahoo non officiel, marchés actions chinois, scraping de presse), parce que leurs droits sont flous ou qu'elles ne couvrent pas la crypto.
- **day-trader-skill :** l'exécution d'ordres via Alpaca, même en papier. Notre robot a son propre portefeuille fictif, et aucune connexion à une plateforme n'est autorisée.
- **daily_stock_analysis :** les scores d'achat/vente rédigés par un LLM, qui ne sont pas des signaux testés. Chez nous, l'IA commente des signaux déjà testés, elle ne les invente pas.

État au 16 décembre 2026 : le point 12 est fait (`market_v20/alerts.py`, voir `docs/V20-ALERT-REGISTER.md`), avec une anti-répétition simple pour le point 13.

Ordre proposé : les points 12 et 13 viennent juste après le point 7 (déjà fait). Ce sont eux qui rendent les alertes fiables et mesurables. Ensuite le point 15, puis les points 14 et 16.
