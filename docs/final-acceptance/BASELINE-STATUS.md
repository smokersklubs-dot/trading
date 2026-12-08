# État de référence — livraison de sources V20 (2026-12-07)

## Vérifié avant le commit de passation
- Repo `smokersklubs-dot/trading` public, branche par défaut main, main au SHA ba747d0c55c090edcf0c3f6b2cdd518a92426a20. V20 source `2a84f1fb57eee2a4bb16cbf2e5e0b65aaa16bef9`. V20 est 366 commits devant main, 0 derrière; 355 blobs suivis dans l'arbre source. Tous les autres heads listés dans SOURCE-MANIFEST.json sont ancêtres de ce SHA, pas de branche à fusionner séparément.
- PR V20 #29 en brouillon. Trois workflows push au SHA V20 de référence passés : [V20](https://github.com/smokersklubs-dot/trading/actions/runs/47868907051), [Paper Engine](https://github.com/smokersklubs-dot/trading/actions/runs/47868907190), [Terminal V5](https://github.com/smokersklubs-dot/trading/actions/runs/47868907275).
- V18 7 tests, V19 6 tests, V20 12 tests = 25 tests spécifiques recherche. Deux campagnes synthétiques de 120 variantes. Fixture mixte 0 bot sélectionné, fixture favorable 2 bots sélectionnés en développement; ensemble rejeté dans les deux. Ce ne sont pas des backtests réels.
- 20 règles long/cash, 120 variantes, 10 groupes, 6 intervalles séparés, import local et portefeuille offline. Acquisition Kraken préparée, frais configurables et ranking descriptif, aucun fichier de marché réel acquis.
- Archive F05 : ancienne évaluation exploratoire avec provenance/usage/unités non résolus, période exposée. Ne pas réutiliser comme holdout.

## Bloqué / reste à vérifier
| Gate | Situation |
|---|---|
| Acquisition 3–5 ans BTC/EUR ETH/EUR | Non réalisée; source et droits à confirmer |
| Backtest V20 sur marchés réels | Non exécuté |
| RD-Agent | Candidat, non installé/exécuté |
| Intégration runtime V20 | Offline, pas connecté au portefeuille persistant |
| UI exhaustive V18–V20 | À auditer, ne pas déduire de Terminal V5 |
| HFT natif | Quarantaine, divergence à résoudre et revue indépendante |
| Installation sur PC/VPS | Non vérifiée |
| Reporting quotidien et surveillance continue | Non qualifiés sur cible |
| Soak 24h/7j / sauvegarde restauration cible | À réaliser |
| Audit indépendant | Non effectué |
| Fusion main / production | Non effectuées, revue préalable requise |
| Capital réel | 0 EUR ; aucun ordre réel autorisé |

La branche de passation ajoute uniquement documentation et protections Git, pas de données de marché ni de configuration privée. L'historique original et les instructions archivées sont disponibles. La liste de fichiers source ne prouve ni présence de fichiers locaux non suivis, ni fonctionnement intégral, ni absence de secrets historiques. Faire un audit avant publication de nouveaux contenus. Les nouvelles CI devront être vérifiées sur le SHA de livraison exact; les anciennes preuves ne sont pas un nouveau test.

## Owner decisions
No Kraken contact for now; no real funds; no paid data subscriptions; actual installation/finalization to be performed in Claude Code on the owner's machine. The owner requested GitHub source delivery; production deployment and main merge are separate gates.
