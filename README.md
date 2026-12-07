# Market Intelligence Terminal

**Research release 1.0.0 — Delta Exchange India | Manual execution only**

A single-service FastAPI application with an enterprise-style responsive interface, public India futures discovery, deterministic technical research, a risk engine, signal review, paper and manual real-trade journals, technical backtesting, and optional external data integrations. The project is a functional research release, not a fully validated institutional terminal. Read `LIMITATIONS.md` before using it. No exchange order endpoint exists in this repository.

## Start here
1. Read `DEPLOYMENT_GUIDE.md`. Upload the contents of this folder (not the outer ZIP) to a new private GitHub repository or a separate branch of your existing one.
2. Configure your Render service, environment variables, and `/health` health check.
3. Open the Render URL and sign in with the environment-configured username and password.
4. Check System Health, then Scan Market. Review rejection reasons and paper test before relying on the analysis.

## Project map
- `app/main.py` — FastAPI routes, secure cookie authentication, startup/shutdown, API controls, exports.
- `app/engine.py` — indicators, deterministic strategies, scoring, risk and monitoring decision rules.
- `app/providers.py` — India REST, limited public WS, optional account balance, Twelve Data, CoinGecko, publisher feeds, Telegram.
- `app/scanner.py` — asynchronous scanning, portfolio constraints, signal and trade lifecycle, alert state.
- `app/backtest.py` — technical-only next-bar replay with cost estimates and adverse stop-first resolution.
- `app/store.py` — SQLite or optional PostgreSQL JSON-state storage.
- `app/static/` — self-contained HTML/CSS/JS, charts drawn in canvas; no Node.js build or CDN required.
- `tests/` — offline automated checks using synthetic and mocked fixtures, not live trading data.
- `render.yaml` — optional Render Blueprint configuration.

## Documentation
`DEPLOYMENT_GUIDE.md`, `USER_GUIDE.md`, `API_INTEGRATION_GUIDE.md`, `TEST_REPORT.md`, `LIMITATIONS.md`, `CHANGELOG.md`.

Do not store API keys in GitHub. Use a read-only Delta key if enabling the optional balance endpoint. Do not use this app to replace exchange-native protective orders or independent decisions. Leverage can cause substantial losses. No signal score is a win probability.
