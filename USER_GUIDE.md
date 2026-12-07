# User guide

## Your workflow
Open terminal → sign in → verify System Health → Scan Market (or enable Auto scan) → inspect qualified results or rejection reasons → open contract detail → independently decide → manually execute on Delta India if you choose → record actual entry details in the terminal → monitor and record actual exit. Use paper mode before live decisions.

## Sections
| Page | Function |
|---|---|
| Overview | Configured capital, available allocation, risk remaining, BTC/ETH snapshots, scanner counts and headlines |
| Live Scanner | Filter qualified, watchlist, rejected, expired and invalidated results; search and sort; open contract |
| Coin Intelligence | Choose any discovered contract, load closed candle chart across eight native intervals, evidence, technical indicators, derivatives snapshot, available fundamentals and news |
| Market Intelligence | Twelve Data reference quotes and changes, broad ticker breadth and quota response |
| Trade Monitor | Manually recorded real positions, estimated P&L, stop/target/partial suggestions, journal-only stop updates and exit records |
| News & Events | Publisher RSS items with heuristic sentiment and severity; no economic calendar |
| Paper Trading | Independent simulated positions; automatic simulated stop/target exits when observed, partial and breakeven behavior; no exchange orders |
| Backtesting | Technical-only historical replay by contract, interval, strategy and direction; bounded 1–90 day range and 5,000 test bars; equity graph and CSV |
| Performance | Separate real-journal and paper closed-position performance |
| Trade Journal | All recorded trades, signal/trade/backtest CSV and state JSON export |
| System Health | Provider states, Telegram test, optional read-only balance request, alert log |
| Settings | Capital, risk, leverage cap, liquidity, estimated cost inputs, scan interval, paper capital, kill switch |

## Defaults from the supplied brief
Capital ₹1,000; planned risk ₹10; maximum leverage 3x; maximum allocation ₹1,000; minimum **net** risk/reward 1:2; score gate 80; 5-minute auto-scan interval (off until enabled). Additional initial assumptions: minimum turnover USD 100,000, spread cap 20 basis points, slippage reserve 5 bps per side plus half spread per side, funding reserve 5 bps per trade, portfolio risk ₹20, daily loss limit ₹30, max 2 positions, consecutive loss cooldown 3 losses for one hour. All are research assumptions, not proven optimal. The ₹85 conversion is exchange-specific and configurable if the official rate changes. Fees use exchange taker commission + 18% GST. Manual account capital is not verified available exchange balance.

## Reading signals
The six entry strategy rules are Trend continuation, Breakout & retest, Momentum expansion, Mean reversion, Liquidity sweep reversal and Compression breakout. Derivatives are a limited confirmation component, not a seventh autonomous strategy. Initial screening uses 15m and 1h; otherwise qualified candidates must also pass 4h and 5m trend/freshness checks. Qualification uses a fixed 70-weight core (technical, structure, volume and spread) normalized to 100; the original 100-weight evidence score and its coverage remain separate. Missing context earns no evidence points and does not change the core score. Conflicting relevant news blocks qualification; macro and funding evidence remain visible. The 80 setting now applies to the core score, not the original composite. No setup means analysis succeeded without a matching strategy. Data failure means the primary analysis could not finish. No probability or expected win rate is inferred. A qualified result is not an execution or guarantee; watchlist and rejected results are not recommendations.

## Manual and paper entries
In Coin Intelligence, open a qualified result and select Record real trade or Start paper trade. Confirm price, integer contract quantity, stop, target and leverage. This records a local position only. Real exchange fills and native stop/target orders must be managed manually. If the fill differs, the app recomputes sizing; it can reject fills that violate its configured assumptions. The monitor polls quotes; it can miss intraperiod moves, stale data and Render sleep gaps. An observed stop/target does not mean a real order was filled. Use Record exit for actual quantities and prices, including partial exits. Tighten stop changes only journal monitoring and cannot modify an exchange order. Estimated costs and P&L are not exchange statements.

## Backtests
Historical replay evaluates technical-only rules on a single timeframe, enters at next bar open, uses conservative stop-first resolution and estimated costs. It is not a test of full live scoring, derivatives/news context, partial exits or all portfolio rules. Results are hypothetical and can be misleading due to current contract specifications, incomplete history and survivorship effects. No calibrated win probability or profitable performance is claimed.

## Risk safeguards
The kill switch blocks new qualification/recording but leaves existing monitor running. Actual losses can exceed planned risk because of gaps, slippage, funding, exchange execution, leverage or outages. Use exchange-native protections independently, and do not treat this tool as a replacement for professional financial advice.
