# Architecture

Browser (HTML/CSS/JS) → authenticated FastAPI JSON routes → scanner/monitor, technical engine, risk engine and backtest → provider adapters → optional PostgreSQL or local SQLite.

One Uvicorn worker runs the scheduler; a scanner lock prevents overlapping scans. A lightweight WebSocket adapter collects exchange status and two reference marks; all execution-reference quotes come from India REST. The dashboard polls application state every five seconds. A single state table persists settings, journal, signals, alert IDs and recent backtest results; runtime candles are cached in memory. Historical replay runs in a background thread within the same service and returns results to the initiating browser request. No separate worker, external cache or order-placement route.

UTC epoch timestamps internally; UI formats IST. Price and exchange quote quantities are separated from INR risk values. The live score sums fixed evidence weights, with missing context contributing zero. Signal lifecycle and real-trade records are separate. All real exchange actions remain outside the application.
