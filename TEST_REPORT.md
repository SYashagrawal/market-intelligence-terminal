# Test report — 7 December 2026

## Executed in local coding environment
Python 3.13.5, FastAPI 0.128.2, httpx 0.28.1, NumPy 2.3.5, Uvicorn 0.48.0, websockets 16.0, Pytest 9.0.2.

- `python -m pytest -q`: **21 passed**, zero failures (final test run, synthetic fixtures and mocked HTTP only).
- `python -m compileall -q app`: passed.
- `node --check app/static/app.js`: passed (syntax only; Node.js not needed by deployed application).

Coverage: closed candle/dedup validation, contiguous gap detection, indicator direction and ranges, long and short risk sizing, margin/lot floor, minimum unaffordable contract rejection, missing specification rejection, cost/P&L arithmetic, non-inflating score, deterministic backtest and gap rejection, SQLite persistence, password hashing, trade status, FastAPI startup/health/authentication/CSRF/settings/export/logout, mocked HTTP pagination/cache/429 cooldown, scanner rejection and simulated stop exit. V1.1 regression tests: NVIDIA exclusion, SOLV inclusion, full-directory identity matching, independent core score, successful no-setup counting vs real data failure, entry drift protection and bounded candle gap repair.

## Not tested or not available
- Public API smoke test attempted with curl against `https://api.india.delta.exchange/v2/products?page_size=2`; failed at DNS resolution (`Could not resolve host`). No actual exchange response was obtained.
- Delta authenticated wallet, live REST/WS, Twelve Data, CoinGecko, RSS and Telegram require network access and/or user credentials. Their integrations were not live-tested.
- PostgreSQL driver is pinned but not installed in local environment; remote persistence not exercised.
- Fresh dependency resolution and Render deployment/build not executed. No load testing, browser automation, device testing, independent security assessment or trading performance validation.
- No testing claim for full requested feature scope. See `LIMITATIONS.md` for omitted/partial modules.

## Re-run locally (optional developer QA)
`pip install -r requirements-dev.txt` then `python -m pytest -q`. No actual credentials are needed for offline automated tests. Deploy and follow the checks in `DEPLOYMENT_GUIDE.md` before considering real-capital use.
