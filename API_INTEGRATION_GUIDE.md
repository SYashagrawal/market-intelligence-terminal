# API integration reference

Documentation inspected 7 December 2026. Actual external network requests could not be exercised from the build environment (DNS unavailable). Provider behavior remains deployment-dependent.

## Delta Exchange India
- Official docs: https://docs.delta.exchange/
- REST base: `https://api.india.delta.exchange/v2` exclusively.
- `GET /products`: futures/perpetual discovery, `states=live`, cursor (`meta.after`) pagination. Product state, trading status, asset class and linear USD specifications checked before scanning.
- `GET /tickers`: futures snapshot including best bid/ask, timestamp, close, turnover, mark/index-related fields and funding/OI when returned. Missing price, spread or stale timestamp blocks qualification.
- `GET /history/candles`: symbol, native resolution, Unix seconds start/end. Backfill chunks limited to 1,800 bars; closed candle validation, cache, deduplication and contiguity checks. No global endpoint fallback.
- `GET /wallet/balances`: optional read-only authenticated check using HMAC SHA-256 `GET + timestamp + request_path` when query/body are empty. Credentials supplied only in server headers. Not used in sizing; manual capital remains authoritative. User must provide a read-only key and satisfy exchange IP rules.
- Public socket `wss://public-socket.india.delta.exchange` subscribes to `system_status` and `mark_price` for BTCUSD and ETHUSD, with exponential reconnect. Only system-status events gate maintenance; execution-reference pricing is REST bid/ask. No private WS.
- 429 respects documented `X-RATE-LIMIT-RESET` milliseconds; bounded concurrency and retries for connection/5xx errors. Not a full token-bucket weighted limiter.
- Price units: exchange conversion documented at INR 85 per USD (https://guides.delta.exchange/delta-exchange-india-user-guide/account-setup/usd-inr-rate). Fee GST 18% (https://www.delta.exchange/support/solutions?articleId=80001177864). Both must be reviewed if exchange policy changes. Linear contract multiplier and margin percentages are read from product specs. Integer lot increments are assumed when explicit increments are absent; unsupported contracts rejected. Exact dynamic exchange margin, liquidation formulas and funding schedules are not replicated.

## Twelve Data
Docs https://twelvedata.com/docs ; credit guidance https://support.twelvedata.com/en/articles/5615854-credits and https://support.twelvedata.com/en/articles/5713553-control-over-api-usage . Uses `/time_series` with hourly data for BTC/USD, ETH/USD, USD/INR, XAU/USD and SPY, and `/api_usage`; each may be unavailable based on entitlement. Refresh cache 15 min, sequential requests, error states per symbol. Reference quotes never used for order pricing or INR settlement. The current implementation does not pre-allocate every credit or automatically discover all plan entitlements; a 429 stops that request and the next cycle waits for refresh.

## CoinGecko
https://www.coingecko.com/en/api and https://www.coingecko.com/en/api_terms . `/api/v3/coins/markets` first 250 ranked assets only, cached; optional `x-cg-demo-api-key`. Symbol-based mapping is heuristic and ambiguous mappings within the response are excluded. Not comprehensive verification of token identity. A separate cached `/api/v3/coins/list` directory permits exact name+symbol matches for additional assets, supplemented by an expanded fallback allowlist and explicit non-crypto exclusions. Neither is a guarantee of correct classification for every future listing. Unknown assets rejected rather than guessing. Use only privately and subject to provider terms; this is not a redistributable data service.

## News
Federal Reserve RSS (https://www.federalreserve.gov/feeds/press_all.xml), CoinDesk RSS (https://www.coindesk.com/arc/outboundfeeds/rss/), Cointelegraph RSS (https://cointelegraph.com/rss). RSS access may change or fail. The app parses recent titles, publication timestamps and original links, deduplicates normalized headlines, classifies limited keywords and maps BTC/ETH/SOL mentions. No verified event-level factual extraction, independent verification, token unlock schedules, full economic calendar or LLM required. No article content stored. Publisher headlines remain untrusted data.

## Telegram
https://core.telegram.org/bots/api . `POST /bot<TOKEN>/sendMessage` with chat ID and plain text. No webhook or incoming command handler. Alert IDs tracked in database. Unconfirmed delivery is not blindly retried because that can duplicate messages. Test button performs a real send if configured. Credentials never rendered in the browser. Existing bot is reused.
