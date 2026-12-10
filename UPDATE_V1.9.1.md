# V1.9.1 — Experimental entry-model comparison and research reliability

## Scope
This is a cumulative `app/` replacement based on the supplied V1.9 archive, not a verified deployment or a profitable strategy. No real exchange orders are placed. Standard live qualification, engine.py and entry.py retain their original rules. The existing 1% maximum structural price stop, 0.75 net reward floor, minimum score, leverage and portfolio/daily budgets, liquidity and volatility gates remain in force.

## Changes
- Original independent 5m / 3m / 1m breakout model is retained and evaluated first. A separately labelled paper-only 1m EMA reclaim / 5m pullback model is tried if it does not pass. The alternative requires a fresh directional close across the prior minute extreme after a pullback, aligned 5m EMA/ROC, no adverse 3m confirmation or strong opposite HTF trend, volume, fresh quotes and a confirmed unbroken recent minute pivot. Its stop includes a noise buffer and must independently pass the same risk engine. It does not require the original same-bar MACD acceleration. Its score weights and shorter local stop are experimental and can produce more stop-outs. No standard qualified signal or standard Telegram entry alert is produced by either research model.
- Distinguish kill switch from abnormal volatility; identify the timeframe(s) with abnormal candles and distinguish the 15m ATR cap. No volatility rule is removed.
- Research counters distinguish attempted and completed evaluations; timeout-cancelled checks are not marked completed or moved to the back of the rotation. Existing eight-contract batch and cycle time budget remain. A completed check may be a rejection or provider failure, not necessarily a successful signal.
- Model identity is shown in active and recent paper candidates. Same-minute signals cannot silently switch model while preserving the previous signal ID.
- Backtesting uses the same new research evaluator; select the existing V1.9 independent 5m (1m replay) mode, 15m parent, 1–3 days, and select each named experimental strategy separately (or All for original-first fallback). Historical execution uses synthetic quote/cost proxies; no historical order book or news. This is not a portfolio or fully live-equivalent simulation.
- Frontend request errors show the API endpoint/method or HTTP status instead of only Failed to fetch. A subsequent successful dashboard refresh clears the specific network/invalid-state-response warning. This improves diagnosis, not server/network availability.

## Deployment
1. Export existing trade and research records first. Render's free SQLite filesystem can be reset on deployment.
2. Replace all files within the existing GitHub `app/` directory with matching paths from this archive (do not create app/app). Tests are optional for deployment. Keep root requirements.txt, Render configuration, secrets and existing environment variables.
3. Commit, deploy latest commit on Render. Verify startup complete and service live. Open the site with Ctrl+F5; the label should say `V1.9.1 Independent timing lab — PAPER ONLY`.
4. Enable Auto Scan; enable automatic paper sampling only if simulated entries are desired. Verify attempted/completed checks and candidate history. If request errors persist, inspect matching Render logs and browser Network status; do not disclose secrets.
5. Run replay for both experimental models over identical windows. Evaluate signal count, net expectancy, drawdown, cost sensitivity, and stop-out frequency before considering any promotion. No guarantee of trades or profitability. Free-tier sleep and bounded queues can still miss events. Do not relax the 1% stop cap to force results.

## Tests
Local pytest: 186 passed (162 existing + 24 parameterized reclaim cases, including LONG/SHORT, strong opposing trend, volatility, missing reclaim, broken/wide pivot, insufficient volume, adverse 3m, news, reward, stale history and kill switch). JavaScript syntax and Python compilation passed. Tests use simulated fixtures; live exchange/Render, historical profitability and actual signal frequency were not tested. The network error in the screenshots is not independently diagnosed.
