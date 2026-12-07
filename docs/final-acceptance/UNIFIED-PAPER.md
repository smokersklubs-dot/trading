# Robot papier unique — décision et reprise du travail

Date : 2026-12-07. Branche : `fix/trader-unified-paper`.
Base examinée : `final/acceptance-audit`, commit `0be735f79e47be8dfd2a212e36a7a53686fa3831`.

## Décision

**Le robot opérationnel retenu est `trader/`.** Il conserve les 120 variantes,
la sélection sur fenêtres passées, le scanner, le risque, le filtre d’actualités,
le portefeuille partagé, les rapports et le cockpit existants. Le tournoi V20
reste le moteur de qualification historique, indépendant du runtime papier.

| Composant | Rôle après consolidation |
|---|---|
| `trader/engine.py` | Une boucle, une sélection, un état durable, un portefeuille |
| `trader/execution.py` | Exécution bid/ask dans ce portefeuille ; aucun runtime ni stockage propres |
| `trader/store.py` | État, journal, snapshots, rapports et commandes dans une seule SQLite |
| `/api/trader/*`, `AutonomousTrader.jsx` | Cockpit principal ; lecture et commande d’arrêt authentifiée |
| `paper_runtime.py` | Référence de tests sur bougies, conservée |
| `paper_stream.py` / `paper_service.py` | Référence d’exécution observée et ancien service synthétique, conservés |

Les références n’ont pas été supprimées. Le terminal garde 21 modules ;
« Référence d’exécution V20 » remplace le deuxième intitulé de robot autonome.

## Corrections de fiabilité

Le runtime acquiert un verrou Linux exclusif avant de charger sa session.
Une deuxième instance ne peut pas écrire le même portefeuille. Une connexion
distincte peut toujours lire les résultats ou enregistrer une commande.

Chaque transition enregistre ensemble l’état, les événements, les snapshots,
les rapports et l’acquittement des commandes. Le premier commit inclut aussi
les métadonnées. Une panne annule la transaction et restaure l’état mémoire.
Le curseur attendu est vérifié sous transaction ; les intentions et la séquence
de cotation sont persistées pour la reprise.

La référence de perte quotidienne est l’équité observée **avant** les premiers
prix et frais du jour UTC. Les pertes de la première bougie et un écart de prix
nocturne comptent désormais. Le nouveau jour réinitialise seulement le blocage
journalier ; il ne lève ni arrêt global, ni kill, ni quarantaine. Cette correction
ne reconstitue pas rétroactivement une référence incorrecte déjà enregistrée
le même jour par une ancienne version : comparer les comportements sur une
nouvelle base synthétique, en conservant l’ancienne.

## Deux modèles explicites, une seule session à la fois

`next_open` reste le modèle existant : signal sur bougies déjà clôturées,
exécution à l’ouverture suivante. Il accepte les fixtures ou les fichiers
historiques revus et leurs coûts explicites.

`bid_ask_fixture` constitue l’intégration vérifiable du modèle sur cotations :

- décision après clôture, exécution sur observation strictement ultérieure ;
- achat au ask majoré du glissement, vente au bid minoré du glissement ;
- frais aux deux jambes, valorisation au bid et limites après coûts et spread ;
- profondeur partagée entre bots d’une même cotation, exécution intégrale ;
- délai minimum 1 s, durée ordinaire d’intention 30 s, âge de cotation maximal 120 s ;
- sortie de risque conservée tant qu’elle n’a pas obtenu de liquidité admissible ;
- refus des cotations périmées, futures, désordonnées, dupliquées ou incomplètes ;
- refus d’un achat dont la sélection a été changée par une commande opérateur.

Ce mode est **strictement synthétique**. La fixture génère une cotation une
seconde après chaque clôture, avec bid/ask à ±5 pb du prix fictif de clôture et
une profondeur fictive de 1 000 unités. Ces valeurs sont des hypothèses de test,
pas des observations de marché ni une reconstruction d’un carnet à partir de
transactions. Une séance journalière rejouée avec une cotation par jour ne
mesure ni la liquidité intrajournalière ni le fonctionnement 24 h/24.

Le mode et les coûts sont immuables dans une base existante. Utiliser une base
distincte pour un autre mode ou une autre source. Le `--follow` refuse aussi
une modification du préfixe de données déjà traité.

## Exécution locale reproductible, sans données réelles

Depuis un checkout de cette branche, sous Python 3.12/Linux :

```bash
python -m trader run --db ~/sklubs-private/trader-bidask-demo.db \
  --synthetic demo-effect --execution-mode bid_ask_fixture \
  --reports-dir ~/sklubs-private/trader-bidask-reports
python -m trader status --db ~/sklubs-private/trader-bidask-demo.db
python -m trader journal --db ~/sklubs-private/trader-bidask-demo.db --decisions
```

Les fichiers et rapports sont hors du dépôt. Le nombre d’ordres et le résultat
de cette fixture ne doivent pas être présentés comme une performance réelle.

Pour un essai du terminal sur un hôte privé doté de Docker, le point d’entrée
est `python -m scripts.local_v20`. Les commandes `doctor`, `prepare`, `check`,
`start --confirm-synthetic`, `status` et `stop` utilisent un projet dédié.
Le lancement vise explicitement `db`, `bootstrap`, `terminal`, `worker`,
`monitor` et `trader`. Une référence en marche, en pause ou en redémarrage
fait refuser le démarrage ; elle n’est pas arrêtée automatiquement.

Le terminal partage la SQLite du robot. Le volume est accessible en écriture
pour enregistrer le kill ; les routes de l’API ne modifient pas le portefeuille.
Une commande d’arrêt est enregistrée immédiatement, puis appliquée au prochain
événement traité. Sans prix ou liquidité admissibles, aucune liquidation n’est
inventée. Une fixture terminée ne produit pas de nouveaux événements.

Le fichier `trader.db.heartbeat.json` atteste de la boucle du processus.
Le mode `fixture_complete` signifie que le rejeu est terminé, même si `--follow`
garde le processus vivant. Ce heartbeat n’atteste pas d’un marché connecté.

## Validation et limites

Les tests ciblés couvrent la comptabilité, les limites quotidiennes, les coûts,
la profondeur, la causalité, l’exclusion de deux processus, la perte d’une
transaction et la reprise entre barre et cotation. La matrice et les preuves
de build/CI sont consignées dans [UNIFIED-PAPER-VALIDATION.md](UNIFIED-PAPER-VALIDATION.md).

L’ancienne CI `paper_service` reste une preuve de référence. Le nouveau job
`trader` du workflow cockpit vérifie le runtime canonique, son terminal et un
redémarrage. Aucun de ces essais courts ne remplace les futurs essais 24 h/7 j.

## Prochaine campagne historique

Le problème de continuité du premier échantillon reste ouvert. Préserver la
période, les originaux et leurs empreintes ; obtenir une explication ou une
correction traçable provenant d’une source autorisée. Avec le validateur
inchangé, le jeu retenu doit satisfaire le contrôle de continuité avant de
terminer les 48 partitions et les deux actifs, puis d’acquérir les 365 jours.

Le registre des essais antérieurs et le scénario documenté de frais/glissement
ne sont pas établis. Ne pas les remplacer par le nombre 120 ou par les coûts
de la fixture. Ils doivent être figés avec la séparation développement/forward
avant de consulter les résultats de la campagne ; toute sélection reste à
qualifier, et une rentabilité réelle demeure inconnue.

Capital réel engagé : **0 €**. Aucun ordre réel, message fournisseur, dépense,
déploiement Contabo ou fusion vers `main` n’est réalisé par cette consolidation.
