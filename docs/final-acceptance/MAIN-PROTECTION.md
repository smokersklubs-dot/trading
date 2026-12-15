# Protection de `main` — préparée, non appliquée

`main` n'a aujourd'hui aucune protection (vérifié le 2026-12-08 : `Branch not protected`, aucun ruleset).
Le ruleset [protection/main-ruleset.json](protection/main-ruleset.json) est prêt. Il n'est appliqué qu'avec l'accord explicite du propriétaire, parce qu'il modifie les réglages de sécurité du dépôt.

## Ce qu'il impose
- **Pas de force-push** (`non_fast_forward`) et **pas de suppression** de `main`.
- **Toute modification passe par une PR**, avec les fils de discussion résolus. Aucune approbation humaine n'est exigée par défaut, car le dépôt n'a qu'un seul mainteneur. Passer `required_approving_review_count` à 1 si un second relecteur est disponible.
- **Vérifications obligatoires**, branche à jour : les 17 noms de jobs des workflows de livraison (`trader`, `cockpit`, `research`, `browser`, `chromium`, `staging`, etc.). `segmented` (closure-segments.yml) est exclu de la liste obligatoire parce que son déclencheur `pull_request` est filtré par chemins (`market_v16/**`, `tests_closure/**`…) : exigé, il bloquerait toute PR qui ne touche pas ces chemins. Il continue de tourner sur les PR qui touchent ces chemins et sur chaque push vers `main`, et son résultat reste visible.
- **`hft-experiment` n'est pas dans la liste.** Il tourne toujours sur chaque PR vers `main` (workflow « HFT experiment (quarantined, non-blocking) ») et son échec reste visible. Il ne bloque simplement pas la livraison du robot, qui n'utilise pas HftBacktest (BUG-005, test d'isolation dans `tests_trader`).
- Aucun contournement (`bypass_actors` vide).

## Appliquer (propriétaire)
```bash
gh api -X POST repos/smokersklubs-dot/trading/rulesets --input docs/final-acceptance/protection/main-ruleset.json
gh api repos/smokersklubs-dot/trading/rulesets   # vérifier
```
Retirer : `gh api -X DELETE repos/smokersklubs-dot/trading/rulesets/<id>`.

Remarque : les noms de jobs génériques (`test`, `browser`, `integration`) existent dans plusieurs workflows. GitHub exige qu'au moins une vérification de ce nom réussisse. Les workflows restent par ailleurs tous visibles sur la PR.
