> **Reprise de consolidation, 2026-12-07 :** décision `trader/` comme robot unique et correctifs sur `fix/trader-unified-paper`. Lire [UNIFIED-PAPER.md](UNIFIED-PAPER.md) puis [preuves de validation](UNIFIED-PAPER-VALIDATION.md) avant les instructions historiques ci-dessous.

# Mission maître — Claude Code : finalisation complète SKLUBS QUANT OS

Date de livraison des sources : 7 décembre 2026. Branche unique : `v20/claude-handoff`. Projet existant V1–V20, historique complet des branches F01–F09 et versions. Ne pas repartir de zéro. Ne pas multiplier les versions pour masquer les blocages. Le propriétaire souhaite finir avec Claude Code, sur sa propre machine.

## 1 — Prise en main et règles impératives
Lire README, CLAUDE.md, AGENTS.md, BASELINE-STATUS.md, SOURCE-MANIFEST.json, tous les runbooks V16 et V17–V20. Vérifier branche, SHA, état Git, fichiers, dépendances, licences, CI sur SHA exact. Créer une branche de travail séparée. Ne pas détruire un checkout, une base ou des volumes existants. Examiner les anciens PR pour conserver les preuves, y compris les résultats négatifs. Les anciens noms de branches dans les documents sont historiques.
- Capital réel = 0 EUR ; portefeuille virtuel cible = 10 000 EUR ; aucun levier, ordre réel, clé d'exchange ou route d'exécution réelle.
- Ne pas envoyer de message à Kraken pour le moment. Aucune nouvelle souscription aux données. Les appels IA payants ne sont permis que sur budget séparé explicitement approuvé.
- Dépôt public : ne pas mettre les données brutes/restrictives, résultats privés, secrets, contrats ou signaux propriétaires dans Git, logs publics ou modèles externes.
- Aucune mise en production, fusion main, changement de visibilité, activation d'un flux externe ou promotion automatique sans revue et autorisation applicables. Aucune fausse preuve, aucun contournement de tests.
- Préserver les fences synthetic-only des services V15/V16, la quarantaine HFT, les droits source/IA et les contrôles de risque. Les modèles ne commandent jamais le portefeuille.

## 2 — Audit et consolidation
Auditer tout le code Python/React, les API, les schémas de base, migrations, tests, composants, agents, workflows et dépendances. Registre des bugs avec gravité, reproduction, cause, correctif, test et état. Prioriser pertes de données, erreurs financières, sécurité, disponibilité et UX. Détecter doubles comptabilisations, commandes non idempotentes, données fictives étiquetées réelles, biais d'anticipation, fuites de validation, références obsolètes, boutons sans action, problèmes de responsive et accessibilité.
Conserver et tester les fonctions V1–V20/F01–F09 ; l'ascendance Git ne suffit pas à prouver leur fonctionnement. Vérifier les modifications de chaque phase, compatibilité des versions, migrations et contrats API. Ne pas fusionner main avant les gates de V16 et revue indépendante.

## 3 — Données réelles gratuites et autorisées
Rechercher les fournisseurs gratuits pour recherche interne et les licences exactes de chaque dataset, provenance, source amont, unités, symboles/venue, fuseau UTC, couverture et droits IA distincts. CryptoHFTData reste candidat à vérifier; Kraken en attente, aucun contact maintenant. Éviter les sources à droit non commercial si usage d'entreprise. Pas de compte payant ni paywall bypass.
Objectif BTC/EUR et ETH/EUR, 3–5 ans si disponibles, 1m/5m/15m/1h/4h/1j. Commencer 1j puis 1h. Ensuite ticks/L2, liquidations, funding, open interest, actualités selon droits et qualité. Ne jamais inventer des trous, substituer une autre devise, masquer données périmées, ou traiter une assertion opérateur comme preuve juridique. Stockage local privé, hashes et manifeste immuables, mesure de capacité. Les flux autorisés devront passer par un nouveau driver paper isolé, sans affaiblir les fences actuels.

## 4 — Recherche quantitative / V20 Alpha Tournament
Conserver les 20 règles x 6 fenêtres (120 variantes) et 10 groupes. Exécuter d'abord le tournoi journalier puis horaire seulement sur fichiers autorisés. Verrouiller plans, dates, frais et multiplicité AVANT évaluation. Inclure toutes les tentatives précédentes; séparer développement, validation chronologique et holdout réellement non consulté. Le jeu F05 déjà exposé n'est pas un holdout. Ne pas régler les paramètres sur forward.
Mesurer rendements nets, P&L, frais, spread, slippage, profondeur, latence, risque, drawdown, Sharpe/Sortino, profit factor, ordres, transactions fermées, taux de réussite et espérance, en distinguant métriques actuellement implémentées et à développer. Comparer cash et buy-and-hold, coûts doublés, régimes marché et stress. Vérifier la parité des moteurs et correction des tests multiples; HAC actuel est approximatif, pas preuve de rentabilité. Détail des échecs et incertitude. Refuser les stratégies insuffisantes; accepter 0 sélection. Le classement forward est descriptif seulement. Un backtest sur données historiques réelles reste une simulation, pas un gain réel.

## 5 — IA et découverte autonome
Évaluer RD-Agent, Qlib, Freqtrade/FreqAI, Optuna, River, XGBoost/LightGBM, NautilusTrader selon besoin, licence, dépendances et coût. Réutiliser les briques V14/V17/V18; éviter de multiplier les moteurs. RD-Agent à installer dans environnement jetable isolé, dépendances/version vérifiées, budget explicitement approuvé, sans secrets, host Docker socket, base de production, portefeuille, raw data interdite ou holdout. Les rôles research proposent un JSON borné, jamais exécution de code non approuvé. Recherche > hypothèse > plan préenregistré > backtest > validation indépendante > paper > revue. Journaliser les essais, les refus et les coûts. Ne pas prétendre avoir exécuté un agent si seul le protocole est testé.

## 6 — Superviseur, portefeuille et sécurité financière
Distinguer moteur V20 offline, coordination V12, runtime V15/V16 synthétique. Finaliser l'intégration paper-only sur données autorisées, après review. 10 bots spécialisés, portefeuille partagé unique de 10 000 EUR fictifs, solde/réservations/positions, realized/unrealized P&L, frais, corrélations, ordres, stop, redémarrage, idempotence. Aucune somme de portefeuilles indépendants. Entrées refusées si données périmées, gap, capital insuffisant, risque excessif ou absence d'avantage. Détection dérive et désactivation contrôlée/auditable; humain pour réactivation/promotion. Le stop close 10% ne garantit pas la perte maximale. Tester cash invariant, duplicates, partial fill, gap, reconnexion, concurrence et restauration. HFT natif reste hors runtime tant que la divergence de comptabilité n'est pas indépendamment résolue.

## 7 — Terminal et expérience utilisateur
Auditer dashboard, marchés/graphiques, Strategy Studio, Alpha Tournament, Warehouse, Opportunity Scanner, AI Research, Bot Supervisor, Paper Desk, Portfolio, Risk, News, Security, journaux, paramètres. Vérifier que les routes réellement implémentées fonctionnent et ajouter les écrans V18–V20 manquants si nécessaire. Ne pas présenter un module offline comme connecté au runtime. Respecter Signal Graphite, tester boutons, formulaires, navigation, chargement, erreur, vide, clavier, accessibilité et responsive desktop/tablette/mobile. Playwright sur environnement isolé, conserver preuves autorisées. Si assets d'origine manquent, identifier les fichiers et demander leur récupération; ne pas prétendre qu'ils sont dans Git.

## 8 — Reporting et exploitation
Préparer rapport quotidien/hebdomadaire/mensuel : timestamp et source, capital initial/actuel, P&L 24h et cumul, positions, coûts, risque, ordre/refus/arrêt, classement net, services, qualité des données, décisions des agents. Absence de données = indisponible, jamais zéro fabriqué. Journal immuable, export privé, scheduler et notifications désactivés tant que runtime et droits ne sont pas validés. Cible 24h/24, aucun service actuellement démontré sur machine propriétaire. Observer paper 90–180 jours après qualification; aucune promesse de rendement.

## 9 — Infrastructure et sécurité
Préparer local Linux avec runbook V16, puis staging Coolify privé séparé du CRM, compose.v16.yaml comme base contrôlée, sans domain public, accès loopback/VPN/tunnel approuvé. Aucun auto-deploy. Vérifier authentification, rôles DB, secrets, dépendances/SBOM, images, API, logs, quotas, stockage, clock, watchdog, backup chiffré hors hôte et restore sur cible distincte, réseau, reprise, kill switch et absence de route réelle. Préserver isolation paper network_mode:none et volumes. Ne pas lancer un remote deploy sans accord; ne pas toucher aux autres services.

## 10 — Qualification et preuves
Exécuter tests unitaires, intégration, e2e, Playwright, API, sécurité, régressions, charge, restore, panne réseau et comptabilité. Exécuter réellement sur cible les soaks 24h et 7j lorsqu'autorisé; un test de 180s ne remplace pas ces durées. Consigner chaque commande, SHA, environnement, date, résultats, erreurs, artifacts privés/partageables. Auditeur indépendant distinct du développeur. CI verte n'est pas une qualification du produit. Aucun bug critique connu non résolu, pas de promesse de zéro bug.

## 11 — Livrables de Claude Code (à produire, pas présumés existants)
Dans docs/final-acceptance/ : MASTER-AUDIT.md, BUG-REGISTRY.md, ARCHITECTURE.md, DATA-SOURCES.md, DATA-RIGHTS.md, STRATEGY-REGISTRY.md, BACKTEST-RESULTS.md, AI-AGENTS.md, SECURITY-AUDIT.md, UI-AUDIT.md, TEST-REPORT.md, DEPLOYMENT.md, USER-MANUAL.md, PRODUCTION-CHECKLIST.md, FINAL-STATUS.md. Ne publier que les métadonnées et preuves autorisées. Résultats réels et informations privées stockés hors dépôt. État de chaque gate = passé avec preuve, échoué, bloqué ou non testé; pas de placeholder présenté comme résultat.

## 12 — Ordre des travaux et décision finale
1. État exact, audit de dépendances, sécurité et régression.
2. Corriger problèmes critiques, UI et contrôles sans retirer les fences.
3. Démarrer le pilote synthétique privé sur cible après accord, valider comptabilité et restore.
4. Acquérir données autorisées, exécuter le tournoi et mesurer les coûts nets.
5. RD-Agent isolé, qualification des stratégies, intégration paper-only contrôlée.
6. Rapports, endurance, revue indépendante et décision go/no-go.
Si un blocage externe empêche une étape, documenter sa cause, poursuivre les travaux indépendants et demander seulement l'autorisation nécessaire. Ne pas déclarer fini sur la seule base de fichiers générés, tests fictifs ou capture d'écran. Préparer une seule demande de fusion complète après validation humaine. Aucun argent réel.
