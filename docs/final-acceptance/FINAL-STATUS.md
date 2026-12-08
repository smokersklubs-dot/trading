# Statut de la consolidation — 2026-12-08

> **Branche de référence : `final/consolidated`** (PR #30 + #31 + #32). 371 tests Linux, 370 OK (1 échec lié au poste, BUG-016). Rapport avant fusion : [CONSOLIDATION-REPORT.md](CONSOLIDATION-REPORT.md). Rien n'est fusionné dans `main`.

**`trader/` est retenu comme robot papier unique.** La branche de correction
`fix/trader-unified-paper` part de `final/acceptance-audit` @ `0be735f` ; sa revue
et sa fusion restent distinctes de toute qualification financière ou exploitation.

| Indicateur | État vérifiable |
|---|---|
| Runtime canonique | `trader/`, même portefeuille et même SQLite pour bougies et bid/ask synthétiques |
| Variantes / groupes de bots | Catalogue existant : 120 variantes, 10 groupes ; sélection en développement |
| Cockpit principal | Autonomous Trader, ouvert par défaut ; 21 modules conservés |
| Références | `paper_runtime`, `paper_stream`, `paper_service` conservés, profils opt-in |
| Capital fictif | 10 000 € par session |
| Capital réel engagé | **0 €** |
| Données de marché | Échantillon initial partiel conservé hors dépôt ; continuité bloquante, journée non validée |
| Campagne annuelle | Non acquise / non exécutée dans cette consolidation |
| Registre des essais antérieurs | Non établi |
| Scénario de frais et glissement sur marché réel | Non établi ; les coûts de fixture ne le remplacent pas |
| Cotations réelles connectées | Aucune |
| Rentabilité réelle | **Inconnue** |
| Déploiement Contabo / argent réel | Aucun |
| Endurance 24 h / 7 j | Non démontrée |

## Livré dans la branche

La référence de perte quotidienne est fixée avant le premier mouvement du jour.
Un verrou empêche deux runtimes d’écrire la même session ; les commandes et leurs
effets sont atomiques. Le modèle bid/ask est intégré au portefeuille existant,
avec coûts, profondeur, limites et sorties de risque persistantes. Le pilote
local lance seulement le robot canonique et le terminal conserve les références.

Les résultats des tests et les limites sont dans
[UNIFIED-PAPER-VALIDATION.md](UNIFIED-PAPER-VALIDATION.md). Les anciens comptes
242/285 tests se rapportent aux commits et périmètres historiques ; ils ne sont
pas la preuve de cette nouvelle tête de branche.

## Prochaine priorité

1. Faire expliquer ou corriger la partition bloquée, avec provenance autorisée,
   en gardant la période, le validateur et les originaux.
2. Terminer les 48 partitions de la journée initiale et vérifier les deux actifs.
3. Acquérir les 365 jours uniquement si les contrôles de cette journée passent.
4. Figer les frais/glissement, le registre d’essais, les périodes et le protocole
   de sélection avant de consulter les résultats des 120 variantes.
5. Produire le classement net et les stress tests vérifiables ; ne retenir pour
   le paper trading que les stratégies franchissant les critères préétablis.

L’installation opérationnelle de RD-Agent sur la machine de l’opérateur et la
qualification continue du robot restent distinctes de cette correction. Les
essais d’installation isolés antérieurs ne démontrent pas ce déploiement.
Aucun contact fournisseur n’est requis pour livrer le correctif logiciel et
aucun message n’est envoyé dans cette intervention.
