# Installation privée du robot unique

La cible est Linux / Python 3.12. Cette procédure décrit la livraison ; aucun
hôte utilisateur ou VPS Contabo n’est modifié par sa préparation.
Lire [UNIFIED-PAPER.md](UNIFIED-PAPER.md) pour le périmètre et les limites.

## Essai synthétique sans Docker

Utiliser un checkout séparé de `fix/trader-unified-paper` et des fichiers hors
dépôt. La démonstration est finie et n’a aucune connexion de marché.

```bash
python -m trader run --db ~/sklubs-private/trader-bidask-demo.db \
  --synthetic demo-effect --execution-mode bid_ask_fixture \
  --reports-dir ~/sklubs-private/trader-bidask-reports
python -m trader status --db ~/sklubs-private/trader-bidask-demo.db
```

Une base créée en `next_open` ne change pas de modèle. Préserver cette base et
créer une autre session pour comparer les deux exécutions.

## Pilote avec terminal et Docker Compose

Le lanceur actuel assemble `compose.v16.yaml` et `compose.v20-paper.yaml`.
Utiliser un projet dédié, sans réutiliser les volumes d’une autre application.

```bash
python -m scripts.local_v20 doctor
python -m scripts.local_v20 prepare
python -m scripts.local_v20 check
python -m scripts.local_v20 start --confirm-synthetic
python -m scripts.local_v20 status
```

Le terminal écoute sur `http://127.0.0.1:8000`, utilisateur `research` ; le secret
local est dans `.env`, jamais dans Git. Le seul robot lancé est `trader`, isolé
du réseau, avec un portefeuille fictif. Les anciens services restent dans des
profils de référence ; une référence active dans ce projet bloque le lancement.

Le terminal partage le volume du robot pour la lecture et la file de commande
kill. Seul `trader` détient le verrou du runtime et écrit les mouvements de
portefeuille. Un heartbeat frais indique un processus vivant ; le mode
`fixture_complete` ne représente pas un flux de marché continu.

`python -m scripts.local_v20 stop` conserve les volumes. Une sauvegarde de la
SQLite doit utiliser une méthode cohérente avec WAL (API SQLite backup ou copie
après arrêt complet), puis être restaurée dans un emplacement distinct pour
vérifier curseur, journal et portefeuille. Les preuves PostgreSQL historiques
ne suffisent pas à certifier la restauration de cette session SQLite.

## Fichiers de marché revus — étape ultérieure

`compose.trader.yaml` reste un worker séparé pour les fichiers locaux revus,
avec coûts explicites et répertoires privés. Il ne télécharge rien. Ne pas le
lancer à côté du pilote synthétique pour constituer un deuxième robot.
Une autorisation sur les transactions historiques ne crée pas une source de
cotations bid/ask : ce mode reste fermé aux données réelles dans cette branche.

L’acquisition initiale demeure bloquée par la continuité ; les conditions de
reprise sont dans [FINAL-STATUS.md](FINAL-STATUS.md). Le déploiement distant et
les essais 24 h/7 j sur la cible n’ont pas été effectués.
