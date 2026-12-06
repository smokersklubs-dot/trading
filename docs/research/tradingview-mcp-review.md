# TradingView indicator MCP review — 2026-12-06
Candidate: https://github.com/daviddme/tradingview-indicator-search-mcp-server
Status: HOLD — no installation, scraping, harvesting, or runtime dependency.
README describes MIT-licensed Node >=22.5 stdio MCP with SQLite corpus, search and Pine source retrieval through public/undocumented TradingView endpoints; upstream claims 60 offline tests, not independently verified.
TradingView terms https://www.tradingview.com/policies/ sections 3, 12, 22 and 27 restrict automated extraction, non-display use, commercial datasets and AI use. Public availability is not permission. MIT covers the server, not authors' scripts or platform content. Do not circumvent controls. Obtain express authorization and check each script license before reconsidering. Official MCP personal exception does not authorize this third-party scraper or automated trading.
## V3 alternative
Use author-owned GitHub repositories with explicit compatible licenses, independently implement standard indicators, use authorized venue OHLCV through CCXT. Candidate resources: https://github.com/TA-Lib/ta-lib and https://github.com/freqtrade/freqtrade-strategies (verify file-level licenses and pin commits).
Add strategy registry: id, version, source URL, author, license, checksum, data provenance, review status, parameters, warmup, repaint/lookahead review, tests. Never execute arbitrary downloaded source. Use isolated deterministic backtests with fees and slippage, walk-forward splits and cash/buy-hold baselines. No live orders.
Claude Code: keep TradingView network integration disabled; implement local registry and manually approved source workflow first. No performance guarantee.
