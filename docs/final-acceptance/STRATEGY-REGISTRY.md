# Registre des stratégies

Source : `market_v20/rules.py` (V20). 20 modèles publics long/cash × 6 fenêtres (8, 12, 16, 24, 32, 48 barres) = **120 variantes exécutables**, regroupées en **10 bots**. Chaque règle renvoie deux bits : entrée (bit 1) et maintien (bit 2). Calcul sur bougies clôturées uniquement ; exécution à l'ouverture suivante.

| Bot | Modèle | Entrée | Maintien |
|---|---|---|---|
| trend | `momentum` | clôture > première clôture de la fenêtre | idem |
| trend | `sma_trend` | clôture > moyenne | idem |
| cross | `dual_sma` | moy. rapide > lente et clôture > rapide | rapide > lente |
| cross | `trend_pullback` | tendance haussière, repli puis rebond | clôture > lente |
| breakout | `donchian` | clôture > plus haut de la fenêtre | clôture > plus bas demi-fenêtre |
| breakout | `range_breakout` | clôture > haut + 10 % de la largeur | clôture > milieu |
| volume | `volume_breakout` | cassure du haut avec volume > 1,5× | clôture > milieu |
| volume | `volume_trend` | volume > 1,5×, bougie verte, > moyenne | > moyenne |
| volatility | `band_expansion` | clôture > moyenne + 2σ | > moyenne |
| volatility | `quiet_breakout` | contraction des ranges puis cassure | > milieu |
| mean_reversion | `band_reversion` | clôture < moyenne − 2σ | < moyenne |
| mean_reversion | `rsi_reversion` | RSI < 30 | RSI < 55 |
| range | `range_reversion` | clôture dans le 20 % bas du range | < milieu |
| range | `oversold_bounce` | précédente < moy − σ, rebond | < moyenne |
| candles | `inside_break` | inside bar puis cassure du haut | > bas précédent |
| candles | `candle_reversal` | englobante haussière | > moyenne |
| structure | `higher_lows` | plus bas croissants, > rapide | > rapide |
| structure | `channel_mid` | > milieu + 20 % largeur | > milieu |
| acceleration | `return_acceleration` | 2e demi-fenêtre accélère | > moyenne |
| acceleration | `range_expansion` | range > 2× ATR, verte, cassure | > rapide |

Stratégies antérieures conservées : `quant_studio/strategies.py` (ema_trend, momentum, rsi_reversion, band_reversion) et 16 règles déclaratives `quant_studio/lab.py::CATALOG` (supertrend, MACD, Donchian, VWAP, …) utilisées par le terminal V5.

## Statut de chaque variante

| Statut | Nombre |
|---|---|
| Validée sur données réelles | **0** |
| Testée sur fixtures synthétiques (CI) | 120 |
| Promue en paper trading | 0 (promotion désactivée par construction) |
| HFT / microstructure (V10, V13 natif) | En quarantaine |

Règle de sélection (développement uniquement) : par bot, la variante éligible (rendement net > 0 sous coûts normaux **et** doublés, ≥ 20 ordres en stress, aucun arrêt de risque) au meilleur score `min(rendements) − max(drawdowns)`. Un bot sans variante éligible reste en liquidités. Aucune sélection sur le rendement historique seul.
