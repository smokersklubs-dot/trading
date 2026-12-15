# Campagne 2 : pré-enregistrement (15 décembre 2026)

Ce document fixe les règles de la campagne 2 **avant** le téléchargement de ses données et avant tout résultat. Il ne contient aucun chiffre de résultat : les rapports restent privés, hors Git.

## Campagne 1 (rappel qualitatif)

- Exécutée le 15 décembre 2026 sur des données Binance Vision privées (BTCEUR et ETHEUR, 1 h, août 2025 à juillet 2026), avec le code `main` 2d2390e (moteur v20-tournament-4).
- Issue : aucune des 120 variantes n'a rempli les critères de sélection fixés à l'avance. Aucune stratégie retenue, aucune promotion.
- Budget de tests multiples consommé : 251.

## Ce qui change, et pourquoi

Trois constats de conception, indépendants des chiffres de la campagne 1 :

| Constat | Changement | Paramètre figé |
|---|---|---|
| Les bots achètent même quand la tendance de fond est baissière. | **Filtre de tendance** : une entrée n'est permise que si la dernière clôture terminée est au-dessus de la moyenne des clôtures des 100 jours précédents. Les sorties ne sont pas filtrées. | `trend_days = 100` |
| Chaque position engage 50 % du capital. | **Mise selon le risque** : la quantité est calculée pour qu'un stop touché coûte environ 0,5 % du capital initial, dans la limite du budget existant par position. | `risk_bps = 50` |
| Aucun stop par position. | **Stop fixé à l'entrée**, à 2 fois l'amplitude moyenne (haut − bas) des 14 bougies terminées avant l'entrée. | `stop_atr_x10 = 20`, `atr_bars = 14` |

Règles du stop, volontairement pessimistes :
- il s'exécute à son niveau, ou au prix d'ouverture si la bougie ouvre en dessous (gap) ;
- une bougie d'entrée dont le plus bas touche le stop compte comme stoppée ;
- frais et slippage s'appliquent comme pour toute vente. Un vrai remplissage peut être pire.

Inchangé : les 120 variantes, l'arrêt global à 10 % de perte, le minimum de 20 ordres en développement, les frais (10 points de base + 5 de slippage par opération, doublés en test de stress), les critères de la porte finale, l'interdiction de toute promotion automatique.

## Données et fenêtres

- Source : Binance Vision, BTCEUR et ETHEUR, cadre CC BY-NC-SA 4.0, usage privé hors ligne. Décision du propriétaire du 15 décembre 2026.
- Période : 1er août 2023 au 31 juillet 2025 (24 mois), choisie parce qu'elle est **distincte et antérieure** à celle de la campagne 1.
- Deux intervalles, chacun avec son plan : **1 heure** et **1 jour**.

| Fenêtre | Dates (UTC) |
|---|---|
| Historique d'amorçage (filtre 100 jours) | 2023-08-01 → 2023-11-30 |
| Développement (sélection) | 2023-12-01 → 2024-07-31 |
| Test jamais vu (forward) | 2024-08-01 → 2025-07-31 |

## Tests multiples

- Essais antérieurs comptés : 251 (budget complet de la campagne 1).
- Chaque plan déclare les 131 hypothèses de l'autre plan comme essais prévus.
- Budget de chaque plan : 251 + 131 + 131 = **513**.

## Engagements

- Aucun paramètre, aucune fenêtre et aucun seuil ne sera modifié après la lecture d'un résultat.
- « Aucune stratégie retenue » ou « pas assez d'ordres » sont des issues valides, jamais présentées comme un gain ou une perte de zéro euro.
- Une stratégie qui passerait la porte reste soumise à une revue indépendante puis à une période en papier. Aucun ordre réel, aucune connexion à une plateforme.
- Le dépôt ne recevra qu'une mention qualitative de l'issue.
