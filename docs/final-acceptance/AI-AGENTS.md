# Agents IA

## État réel

| Composant | Statut |
|---|---|
| Rôles Claude Code / Codex (`.claude/`, `.codex/`, AGENTS.md) | Configurés, lecture seule, paquets assainis (F06/F08) |
| Optuna (V14) | Intégré, borné aux filtres déclarés, données de développement synthétiques |
| River (V17) | Intégré (0.23.0), apprentissage en ligne avec étiquettes retardées, synthétique |
| Microsoft RD-Agent | **Non installé** |
| Microsoft Qlib | Non intégré |
| Freqtrade / FreqAI | Non intégré (GPL-3.0 : service isolé seulement si adopté) |
| XGBoost / LightGBM | Non intégrés |
| NautilusTrader | Non intégré |
| HftBacktest | Quarantaine (défaut amont #316) |

## Recommandation d'intégration (éviter la redondance)

1. **Garder** Optuna + River (déjà là, légers, MIT/BSD).
2. **Ajouter LightGBM** (MIT) seulement quand un jeu de données réel autorisé existe ; XGBoost redondant.
3. **RD-Agent** (MIT) : environnement séparé (VM ou conteneur sans réseau sortant hors API LLM approuvée), checkout assaini sans `.env`, sans base, sans données réservées, sans moteur d'exécution ; sortie = propositions JSON déclaratives dans `experiments/proposals/` validées par l'opérateur. Coût LLM à budgéter et activer explicitement par le propriétaire.
4. **Qlib** : chevauche V20 + Optuna pour des données crypto barres ; à évaluer plus tard.
5. **Freqtrade/FreqAI, NautilusTrader** : moteurs complets redondants avec le simulateur interne ; ne pas intégrer tant que la parité n'est pas un objectif.

## Cycle autonome (cible)

Recherche → hypothèse pré-enregistrée (V18) → développement (données de dév. seulement) → backtest V20 → validation indépendante (humain) → paper trading → rapport quotidien → amélioration. Les agents **proposent** ; ils ne peuvent ni modifier les limites de risque, ni approuver leur propre proposition, ni promouvoir, ni exécuter d'ordre.

## Blocage

L'installation de RD-Agent nécessite une décision du propriétaire sur l'environnement isolé et le budget LLM. Non effectuée.
