# F04 — Professional visual validation

## Baseline
F03 commit 0d56130ad9c425de1c1129596af4c2f88ca321ac: all five push workflows passed, 61 unit tests, exact benchmark parity, historical reproducibility, Docker + isolated restore with three identical populated tables, Chromium. Baseline screenshots in Actions artifact 16006720707 (F03). Main remains unconsolidated; F04 is a development candidate.

## Implemented design choices
- Dark, high-contrast, restrained research workspace; responsive layouts, sticky desktop section navigation, keyboard focus and touch-friendly mobile controls. No remote font/assets.
- Market chart using existing Lightweight Charts v5 with real data from the selected research dataset, last/hover OHLC readout, volume overlay, causal SMA20 and 60/120/all candle display ranges (not new timeframes).
- Explicit simulated/declared source and timeframe, no live market feed. Synthetic timestamps remain demonstration timestamps; no invented prices.
- Structured rule builder with condition numbering, accessible field/delete labels, clear AND/OR groups, and action hierarchy. Preserves flat V7 rule schema and backend.
- Result cards and equity chart, descriptive ranking, jump links to journal and research modules.
- AI Supervisor states explicitly that no model is connected; displays actual available CLI workflow, separate validation and risk gate. No fake live agent status.
- Loading/empty/error states, readable source metadata. Existing authorization/data/engine code unchanged.

## Verification
Existing browser_f02.py remains a full functional browser smoke. New browser_f04.py checks navigation, range buttons, SMA and volume toggles, builder edits, backtest result chart, five viewport sizes (1440, 1024, 768, 390, 360 pixels), no document overflow, AI status, no uncaught JS errors. Screenshots from desktop/tablet/mobile and AI control center are saved to the CI artifact terminal-browser-screenshots. Verify exact final commit and inspect actual screenshots; do not claim visual sign-off merely from automated checks. Historical/quantitative/DB workflows retained.

## Review and next
Aesthetic and accessibility assessment remains human-reviewable. No claim of full WCAG compliance, Safari/Firefox certification or production usability. No model connection, authorized live feed, new data acquisition, remote deployment or main merge. F05–F10 and security/privacy gates still pending. Follow F03 local installer. 
