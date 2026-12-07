# Known limitations and acceptance gaps

This is a functional **research release** delivered in one archive. It is not a fully completed implementation of all 33 sections of the specification, and it must not be described as fully tested, production-grade or profitable. The following are material gaps relative to the requested acceptance criteria.

| Requested area | Delivered / gap |
|---|---|
| Exchange integration | India REST discovery, tickers and OHLCV, optional wallet and limited WS implementation. No live API smoke tests (DNS failure); no private position retrieval. Exact account margin, funding and liquidation calculations are estimates. |
| Contract universe | Cursor discovery for futures; eligible crypto classification uses expanded fallback allowlist, exchange metadata/stock exclusions and full CoinGecko directory name+symbol matching (when available). May reject valid new/small coins or misclassify an ambiguous ticker. No claim of complete coverage. |
| Market engine | Cache, closed bars, basic freshness, concurrency and retries. BTC/ETH mark/system status WS only; no order-book/trade/candle WS subscription universe, signed trades or full order flow. REST polling is used for scanner/monitor. |
| Technical engine | EMA, ATR, RSI, MACD, ADX/DI, Supertrend, stochastic RSI, ROC, OBV, rolling VWAP, Bollinger, volatility, basic swing/break/retest/sweep and FVG candidates. No complete SMC taxonomy, divergence, volume profile, candlestick catalog or CVD. |
| Timeframes/regime | All eight native timeframes accessible on coin page. Scanner uses 15m and 1h for initial screening and 4h/5m for otherwise qualified candidates; simple per-asset regime plus reference context, not complete all-timeframe global regime selection. |
| Strategy validation | Six deterministic technical entries plus limited derivatives confirmation. No fully independent derivatives strategy, calibrated score, walk-forward optimization, model learning or validated edge. Some strategy/score combinations may rarely qualify. |
| Fundamental/news | Basic CoinGecko market/supply data, reference prices and RSS heuristic sentiment. No tokenomics research, unlock/on-chain integration, news verification, event schedule, full affected-asset mapping or broad impact-horizon modeling. Missing context earns no full-evidence points. Core qualification now uses independent fixed technical/structure/volume/spread weights; its threshold has not been calibrated. Conflicting relevant news blocks qualification. |
| Signal lifecycle | Qualified/watchlist/rejected, expiry and stop-side invalidation, unique ID, actual position journal. No complete entry-zone touch lifecycle or multi-target execution workflow. |
| Risk | Linear-contract math, fee/GST, fixed INR conversion, lot floors, estimated spread/slippage/funding, basic portfolio/daily loss limits, same-symbol exposure rejection, max leverage 3x, kill switch and rough liquidation-distance check. No exchange-native margin/liquidation calculation, dynamic account balance sizing, full asset correlation limits, or guaranteed max loss. |
| Trade monitor | Quote-based monitoring and P&L estimates, partial/stop/target/breakeven suggestions, journal-only tighten stop and real exits; paper partial/target/stop simulation. No full technical re-evaluation, advanced trailing stop/hysteresis, exchange fill reconciliation or confirmed-trade chart capture. Polling may miss intraperiod price touches. |
| Backtest | Deterministic technical-only single timeframe replay, next-bar entry and adverse stop-first execution, current specs and fixed costs; metrics, equity curve and CSV. No historical news/derivatives/score, no partial/trailing execution model, out-of-sample walk-forward or Sharpe/Sortino. Drawdown uses closed-trade equity, not intra-trade mark-to-market. No historical universe or portfolio replay. |
| Paper and learning | Separate simulated/real records and performance. No validated strategy optimization/approval workflow; entry is manually simulated. |
| UI | Twelve functional navigation sections and locally rendered canvas charts. Basic chart rendering rather than TradingView-quality zoom, full overlays and mobile device/browser testing. No automated browser visual QA. |
| Telegram | Qualified, expiry/invalidation and changed trade-status alerts, test send, recorded delivery state. Does not implement every requested alert type or guaranteed delivery/retry. No live send tested. |
| Persistence | SQLite tested; optional PostgreSQL code path not exercised. JSON/CSV export, no restore UI or migrations from earlier projects. State held as one JSON document, intended for a single user/instance, not high-volume multi-user production. |
| Render | Deployment configuration supplied; no actual Render deployment performed, no network-enabled package install, no 512 MB load test. Free sleep/restarts interrupt scanning and trade monitoring. |
| Security | Local login/session/CSRF tests pass; no independent penetration test, infrastructure audit or long-running production security review. Sessions in memory, one worker only. |

## Important decisions
- Used lightweight deterministic rules instead of heavyweight AI/ML. The original weighted evidence score and new core score are research heuristics; unavailable context earns no full-evidence points; `Probability not validated` is intentional.
- No automated exchange order placement, modification, cancellation or closing functions. Paper actions operate only on local records.
- No live credentials requested or included. No real trading data was manufactured. Test fixtures exist solely in `tests/`.
- Default capital/risk values match the supplied brief; additional thresholds are explicit configurable assumptions. Check estimated position sizing against exchange values before making independent decisions.
- Provider errors, stale/incomplete price data and inadequate risk constraints can produce no trades. Do not lower gates solely to make the scanner produce signals.
- Free-tier suspension can interrupt alert delivery; use exchange-native protective controls independently. No software can guarantee trading profit or a maximum realized loss.
