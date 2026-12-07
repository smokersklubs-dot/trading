# Preuves de consolidation du robot papier

Date : 2026-12-07. Base : `0be735f79e47be8dfd2a212e36a7a53686fa3831`.
Branche de correction : `fix/trader-unified-paper`.

## Vérification locale

Environnement Linux, Python 3.12.16 ; données exclusivement synthétiques.
Les suites ci-dessous ont été exécutées sur les changements de cette branche.

| Suite | Tests réussis | Portée |
|---|---:|---|
| `tests_trader` | 76 | Robot, coûts, risque quotidien, verrous, transactions, CLI, causalité et reprise |
| `tests_terminal_v20` | 11 | Routes authentifiées, session, journal, équité, commande kill et résultats absents |
| `tests_reporting` | 8 | Réconciliation des rapports et traitement des informations manquantes |
| `tests_v18` | 7 | Catalogue et protocole de recherche existants |
| `tests_v19` | 6 | Backtest existant, causalité, coûts et contrôles de données |
| `tests_v20` | 52 | Tournoi, métriques, références papier et lanceur consolidé |

**Total : 160 tests réussis, aucun échec.**

Commandes reproductibles :

```bash
python -m unittest discover -s tests_trader -v
python -m unittest discover -s tests_terminal_v20 -v
python -m unittest discover -s tests_reporting -v
python -m unittest discover -s tests_v18 -v
python -m unittest discover -s tests_v19 -v
python -m unittest discover -s tests_v20 -v
cd terminal
npm ci --ignore-scripts --no-audit --no-fund
npm run build
npm audit --omit=dev --audit-level=high
```

Le build Vite réussit. L’audit npm des dépendances de production remonte
0 vulnérabilité. Le build conserve un avertissement de taille de bundle
supérieure à 500 kB ; aucune optimisation supplémentaire n’a été introduite
dans cette correction. Compilation Python, lecture YAML et `git diff --check`
sont vérifiés.

## Pannes et limites effectivement exercées

- Panne SQLite après écritures de contrôle/état/journal/snapshot mais avant la
  fin des rapports : rollback complet, mémoire restaurée, commande toujours
  en attente ; réessai identique au témoin sans incident.
- Deux connexions et deux processus tentant d’écrire la même session : refus
  du second writer ; commande opérateur et lecture toujours possibles.
- Reprise entre bougie clôturée et cotation : intention et `quote_due` durables,
  reprise sans doublon de fill ni de coût.
- Frais et glissement sur la première bougie, perte nocturne et nouveau jour :
  référence quotidienne préservée, blocage maintenu à la reprise.
- Cotation périmée/future, doublon, séquence manquante, horodatage égal à la
  clôture, source externe ou prix invalides : refus sans mouvement financier.
- Kill avec profondeur insuffisante au-delà du TTL : la position et la sortie
  de risque persistent jusqu’à une cotation ultérieure suffisamment liquide.
- Approbation d’une nouvelle sélection entre signal et cotation : aucun achat
  résiduel issu de l’ancienne sélection.
- Modification de données futures : aucun effet sur les décisions et résultats
  déjà produits ; modification du passé traité en `--follow` : arrêt explicite.

## CI et tests sur conteneurs

Le workflow `tournament-v20.yml` exécute les suites de recherche, reporting,
API et robot ainsi que le benchmark synthétique.

Le workflow `paper-cockpit-v20.yml` distingue deux jobs :

| Job | Preuve recherchée |
|---|---|
| `cockpit` | Référence historique `paper_service`, sélection explicite du profil V20 ; aucun `trader` concurrent |
| `trader` | Pile canonique, session unique, heartbeat, un redémarrage, navigateur desktop/mobile, authentification et kill enregistré |

La première CI du robot (`82140f6`) a détecté un refus de démarrage sur projet
Docker neuf : `compose ps --format json` renvoyait une sortie vide. Le lanceur
accepte désormais explicitement le vide, le tableau JSON, l’objet unique et le
JSON par ligne, tout en refusant les données illisibles. Un test de régression
couvre ces formes et conserve le refus des références actives.

Docker n’est pas disponible dans l’environnement local de cette intervention.
Les résultats GitHub Actions doivent être lus sur le commit livré ; la présence
du workflow ne vaut pas exécution réussie. Le statut des exécutions est indiqué
dans la PR brouillon, sans réutiliser les anciens résultats comme certification.

## Ce que ces tests n’établissent pas

Ils ne démontrent ni autorisation d’un nouveau flux, ni qualité du premier jour
de marché, ni performances sur 365 jours, ni robustesse statistique d’une
stratégie réelle. Ils ne constituent pas une endurance 24 h/7 j, une restauration
sur la cible, un audit de sécurité indépendant ou un déploiement Contabo.

La revue croisée du code et les scénarios synthétiques ont permis de corriger
des défauts concrets ; ils ne prouvent pas l’absence de tout défaut. Les tests
de dépendances/licences Python, de migration PostgreSQL et de sauvegarde sur
cible n’ont pas été réexécutés dans ce périmètre : aucun fichier de dépendances,
de migration ou de licence n’a été changé.

**Capital réel engagé : 0 €. Aucun résultat financier réel n’est produit.**
