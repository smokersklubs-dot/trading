# Sources de données

**État : aucune donnée de marché réelle n'a été téléchargée ni importée dans le cadre de cet audit.** Tous les résultats existants sont synthétiques.

| Source | Contenu | Coût | Statut | Usage prévu |
|---|---|---|---|---|
| Kraken — archives OHLCVT officielles (support.kraken.com, article 360047124832) | Bougies 1/5/15/60/240/720/1440 min, toutes paires, jusqu'au 2026-09-30, SHA256 publiés | Gratuit | **Autorisation écrite requise** (avis API Kraken) — non obtenue | Historique long 1 j / 1 h BTC/EUR, ETH/EUR (2022→2026) |
| Kraken — API REST publique `OHLC` | 720 dernières bougies max | Gratuit | Idem : autorisation requise pour usage non personnel | Pilote journalier ≤ 719 jours |
| Kraken — trades / carnet (API publique, WebSocket) | Transactions, profondeur | Gratuit | Collecteur V8/V16 prêt mais **désactivé** | Microstructure après autorisation |
| CryptoHFTData | Trades, carnets, liquidations, funding (selon couverture) | Offre gratuite à vérifier | Conditions : recherche interne permise, redistribution interdite ; couverture spot EUR et droits amont non confirmés | Candidat |
| Flux officiels Fed / SEC / BCE (RSS) | Actualités macro | Gratuit | Client V17 (parser restreint) ; non activé | Journal d'actualités point-in-time |
| GDELT DOC 2.0 | Métadonnées d'articles | Gratuit | Candidat, conditions à vérifier | Contexte actualités |
| Jeu académique F05 | Historique de recherche | Gratuit | Importé localement par le passé, **exposé** (ne peut plus servir de holdout) | Exploratoire seulement |

## Non couverts gratuitement de manière vérifiée

- Liquidations, open interest, funding : produits dérivés ; Kraken Futures publie certaines données publiques mais les droits d'usage n'ont pas été revus. Non intégrés.
- Carnet d'ordres historique profond : pas de source gratuite et licite identifiée pour BTC/EUR.

## Contrôles appliqués à toute importation (`market_v20/data.py`)

Fiche de revue obligatoire (source, venue, EUR, intervalle, SHA256, `reviewed=True`, référence d'autorisation, coût 0) · hash vérifié · horodatages entiers UTC alignés sur l'intervalle · aucune bougie future ou non clôturée · **aucune lacune tolérée, aucun comblement** · OHLC cohérents, volume > 0 · plafond 600 000 lignes / 128 Mio.

## Plan d'acquisition recommandé (après autorisation)

1. Écrire à Kraken (marketdata@kraken.com) pour confirmer l'usage de recherche privée — **action du propriétaire**, non effectuée.
2. Télécharger les archives officielles, vérifier SHA256, extraire XBTEUR / ETHEUR en 1440 et 60 min.
3. `python -m market_v20.prepare_kraken --mode archive …` sur une machine privée (Linux/WSL), sortie hors dépôt.
4. Lancer le plan V20 (voir USER-MANUAL.md). Jamais dans GitHub Actions public.
