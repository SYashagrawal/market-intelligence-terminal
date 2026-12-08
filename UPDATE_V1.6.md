# Market Intelligence Terminal V1.6 — selective strategy qualification

## Install (requires V1.5)
Export trade records and JSON backup before deploying; free Render filesystem may be lost. Extract this ZIP and replace the following files in the same GitHub paths:
- app/engine.py
- app/scanner.py
- app/main.py
- app/backtest.py
- app/static/app.js

The test file is optional for deployment. Commit all five source files together and deploy latest commit on existing Render service. Hard refresh browser. Verify Auto Scan after restart. No new credentials or environment variables. Existing settings, trade records and positions are not intentionally changed; V1.5 migration stays unchanged. Old qualified signals expire on app startup as before.

## Changes
- Original strict path stays in place. Grouped 1h trend/ADX rule is still counted as one of the original four rules, but direction, ADX and DI are reported separately with values.
- For Trend continuation, Breakout & retest, Momentum expansion only: a 3/4 candidate may proceed if the *only* failed original rule is HTF trend/ADX and the 1h trend is aligned, 15 <= ADX < 20, and directional DI supports the trade. ADX 15 is a conservative research hypothesis, not an empirically optimized threshold. Mixed or opposite HTF direction is not excused. Missing volume, pullback, momentum, retest, candle or other triggers are never waived by this path. Other strategies retain original rules; strong opposite HTF (ADX >=20) blocks.
- Conditional candidates are provisional until 4h and 5m data are available and non-opposing. Conditional path additionally needs non-abnormal extra candles and 5m directional MACD histogram, ROC and closed candle. If missing/conflicting, it is watchlist, not qualified. Existing core score and freshness, drift, spread, liquidity, news, kill switch, exposure, cost and risk checks remain.
- 1% maximum price stop (not a forced fixed stop), flexible target, and leverage-scaled risk unchanged. Loss may exceed estimated stop loss due to gaps and execution costs. At configured 1000 INR and base 10 INR the budget scales to 10/20/30 at 1x/2x/3x subject to existing limits.
- Table, coin evidence and Telegram distinguish Strict vs Conditional ADX. No score inflation. No automatic orders. No intrabar signal or new entry timing logic; entries still use closed-candle confirmation and drift protection.
- Backtesting: choose 15m then Strict only or Strict + conditional. Fetches independently closed 1h/4h/5m candles, checks alignment, score (no historical spread credit), and shared extra confirmation. Result groups distinguish path. Other timeframes remain strict-only single timeframe proxies. No historical liquidity/spread/news/funding, walk-forward or full intraday daily loss simulation; current specifications and cost assumptions used. Results not directly equivalent to live trades. Missing historical windows skip candidate evaluations and are counted. Running identical date windows is preferable; current UI uses trailing days, so runs near one another may differ at endpoints.

## Verification
- Local Python 3.13.5: 93 tests passed (68 existing, 25 new). Synthetic/mock cases for aligned LONG/SHORT, ADX boundaries, missing trigger, opposite trends, 1% stop cap, conditional extra confirmation, mocked scanner lifecycle and historical replay reproducibility.
- JavaScript syntax check and Python compilation passed. No live API connectivity or actual Render deployment, browser E2E test, or out-of-sample strategy profitability established.

## Operating instructions
First paper trade new Conditional ADX signals. Compare strict-only and strict+conditional on same 15m symbol and trailing days; inspect trade count, net expectancy, profit factor, drawdown and conditional group results. Use multiple market regimes and independent test windows; do not interpret tests or scores as win probability. No guarantee of more signals, fewer losses, or profits. If no signal, open diagnostics; a high score alone cannot bypass safety gates. Rollback: restore the five previous V1.5 files and redeploy (restore backup separately if needed).
