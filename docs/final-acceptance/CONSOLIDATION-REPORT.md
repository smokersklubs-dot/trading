# Rapport de consolidation — branche `final/consolidated` (2026-12-08)

Une seule branche de référence, un seul robot (`trader/`), une seule architecture.
Rien n'est fusionné dans `main` sans accord du propriétaire. Aucun argent réel,
aucun ordre réel, aucun déploiement Contabo, aucune dépense, aucun contact Kraken.

## Ce qui a été fusionné

| Source | Commits | Contenu retenu |
|---|---|---|
| PR #31 `final/acceptance-audit` (Claude) | jusqu'à `0b9cce5` | Audit, métriques V20, reporting, robot `trader/` (120 variantes, apprentissage, scanner, régimes, risque, news, rapports jour/semaine/mois), cockpit, fusion des livraisons ChatGPT jusqu'à `c54028b` |
| PR #32 `fix/trader-unified-paper` (ChatGPT) | `82140f6`, `5d4f87b` | `trader/execution.py`, transactions atomiques, verrou d'écriture, perte quotidienne, pilote `local_v20` sur le robot unique, tests de sécurité, test navigateur du robot |
| PR #30 `v20/claude-handoff` (ChatGPT) | `fd6f412` | `market_v20/prepare_cryptohft.py`, ses tests, `V20-FIRST-AUTHORIZED-HISTORY.md` |

Les 12 fichiers absents de la PR #31 sont tous présents (vérifié par comparaison des arborescences : aucun fichier des branches #30 et #32 ne manque).

## Comparaison des deux implémentations bid/ask

Les deux branches partaient de `0be735f` et ajoutaient chacune une exécution bid/ask à `trader/`.

| Protection | PR #31 (`f56ba9a`, retiré) | PR #32 (`trader/execution.py`, conservé) |
|---|---|---|
| Achat au ask, vente au bid, glissement et frais | oui | oui |
| Profondeur affichée partagée entre bots | oui | oui |
| Exécution tout ou rien sur un portefeuille candidat, puis rapprochement | non | **oui** |
| Plafonds exposition / symbole / corrélation recalculés au prix coté après coûts | partiel (avant cotation) | **oui** |
| Délai minimal et durée de vie des intentions | âge de cotation seulement | **oui** (TTL 30 s, délai 1 s, âge ≤ 120 s) |
| Sorties de risque conservées jusqu'à une cotation exécutable | sortie reportée à la barre suivante | **oui, intention persistante** |
| Séquence de cotations, profondeur non réutilisable après reprise | non | **oui** |
| Source de cotation | synthétique ou fichier local revu | **synthétique uniquement** (plus strict, aucune activation de données) |

Décision : la version de la PR #32 est conservée. Mon implémentation (`fill_model`, fonctions de cotation de `trader/market.py`, `buy_qty`, évènement `exit_deferred`) et ses 6 tests sont retirés pour ne pas maintenir deux chemins. La tuile « Exécution papier » du cockpit est conservée, branchée sur `execution_mode` et `pending_intents`.

## Persistance, sécurité et reprise (contrôlés)

| Point demandé | État dans la branche | Preuve |
|---|---|---|
| Transactions SQLite atomiques | état, journal, snapshots, rapports, métadonnées initiales et acquittements de commandes dans une transaction ; état mémoire restauré si le commit échoue | `tests_trader/test_store_safety.py`, `test_engine_quotes.py` (pannes injectées) |
| Verrou d'écriture | un seul runtime par session (verrou exclusif Linux, contrôle du curseur attendu) ; API et CLI peuvent toujours envoyer des commandes | `test_store_safety.py` |
| Perte quotidienne | `begin_day` fixe la référence avant le premier prix ou frais du jour ; conservée à la reprise | `test_daily_risk.py` |
| Reprise après interruption | rejouer une barre ne fait rien ; historique traité modifié refusé ; configuration de session immuable | `test_trader.py`, `test_cli_safety.py` |
| Arrêt d'urgence | appliqué au prochain événement traité ; sorties en attente d'une cotation exécutable, jamais de liquidation inventée ; reprise par commande confirmée | `test_trader.py`, `test_engine_quotes.py`, `tests/browser_trader.py` |
| Santé du conteneur | pulsation JSON (heure, PID vivant) | test Docker local ci-dessous |

## Tests exécutés

- Linux (WSL Ubuntu, Python 3.12) @ `be3ebec` : **371 tests, 370 OK**. `tests_trader` 76, `tests_v20` 55.
- Échec restant : 1 test de socket V16 (BUG-016). Sur ce poste, chaque écriture forcée prend 0,5 à 0,7 s, et la protection contre les écarts d'horloge coupe la capture comme prévu. Le même échec se produit sur l'ancien commit `0be735f`. Code non modifié et test non contourné.
- Build du terminal : OK.
- Docker local (`compose.trader.yaml`, fixture synthétique, mode bid/ask) : image construite, 240 barres, 384 ordres fictifs, 27 541,97 € fictifs, 281 rapports. Réseau inaccessible, système de fichiers en lecture seule, pulsation correcte.
- Playwright (`browser_trader.py`, `browser_v20.py`, `browser_v16.py`) : exécuté par la CI. Les workflows V20 sont maintenant déclenchés sur `final/**` et sur les PR vers `main`.

## Connu et non corrigé volontairement

- `hft-experiment` (workflow V13, PR vers `main`) échoue sur un défaut amont de `hftbacktest` (BUG-005). Le HFT reste en quarantaine, et le test n'est pas affaibli pour obtenir une CI verte.
- Aucune donnée réelle, pas d'endurance 24 h / 7 j, pas de qualification financière : ce sont des étapes distinctes.
- `prepare_cryptohft.py` ne s'exécute qu'après une revue des droits signée par hash ; il n'a pas été lancé.

## Corrections après revue de la PR #33 (CI @ `80c5c7a` : 22/24 workflows verts)

| Échec | Cause | Correction |
|---|---|---|
| F02 acceptance — Chromium (`tests/browser_f05.py:15`) | Le module par défaut du centre de contrôle est passé de « Data Warehouse » (premier de la liste) à « Autonomous Trader » lors de la consolidation. Le test supposait le Warehouse ouvert par défaut. Le module Warehouse n'avait pas changé. | Le test ouvre explicitement le module « Data Warehouse », comme les autres tests navigateur le font pour leur module. Toutes les assertions sont conservées. |
| V13 — `hft-experiment` | Défaut amont de `hftbacktest` 2.4.4 (BUG-005). | Job déplacé dans un workflow à part, `hft-experiment-quarantine.yml` (« quarantined, non-blocking »). Il tourne toujours sur les PR vers `main` et son échec reste visible : pas de `continue-on-error`, aucune assertion modifiée. Le workflow de livraison « V13 execution research » ne contient plus que `replay` et `browser`. Nouveau test : `trader/`, l'API du robot et l'image Docker ne référencent ni `hftbacktest` ni l'adaptateur HFT. |
| Socket V16 (local) | Disque WSL lent (BUG-016) ; **réussi dans la CI GitHub**. | Documentation conservée ; à revérifier sur le serveur cible. |

## Vérifications de livraison

- **21 modules** du terminal déclarés et tous affichés. Autonomous Trader est le module par défaut.
- **Un seul robot actif** : le pilote V20 (`compose.v20-paper.yaml`, lancé par `local_v20`) ne démarre que `trader`. `paper-v15` et `paper-v20` sont derrière les profils `reference-v15` / `reference-v20`. La pile historique `compose.v16.yaml` lance encore `paper-v15` pour ses propres tests d'acceptation V16 ; ce n'est pas le pilote V20.
- **Aucun déploiement automatique** : aucun workflow n'utilise de secret, de connexion SSH, de registre, de `docker push` ou de webhook. Une fusion dans `main` ne déclenche que des tests. `main` n'a pas de protection de branche ni de vérification obligatoire configurée sur GitHub.
- **120 variantes** et **toutes les protections** inchangées par ces corrections.
