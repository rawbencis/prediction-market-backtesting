# BTC spot lead-lag (5m up/down): findings

**Status (2026-11-11): the June–July backtest was not harvestable at any speed we could reach, because Polymarket held taker orders for 250 ms then. The hold was reportedly cut to 50 ms on 2026-08-17, so June–July says little about today. A read-only shadow recorder (5 assets, 5m and 15m) is built to measure the current edge and the colocation uplift.**

## Correction: the exchange taker delay (found 2026-11-11)
- Polymarket holds marketable orders on crypto up/down markets before matching ("taker delay"). Per its docs and developer announcements:
  - 500 ms until 2026-02-18;
  - 250 ms through June–July 2026 (orders locked during the hold from 2026-06-05);
  - reported cut to 50 ms on 2026-08-17 (third-party write-ups of the @PolymarketDevs announcement; the docs page still said 250 ms in late August). Verify per market with `GET clob.polymarket.com/clob-markets/{condition_id}`.
- Effect on the June–July study: a Tokyo order would have matched about 130 ms + 250 ms ≈ 380 ms after the Binance move, not 150 ms. The reachable rows were 250–500 ms:
  - walk-forward before the holdout +$440 to +$267 over 37 days; in the holdout −$26 to −$72;
  - frozen pick 2.0 to 1.4 ¢/share before the holdout, +0.2 to −0.6 in it.
- So the earlier instruction to judge on the 150 ms row was wrong, and the weekly table below (150 ms) overstates what was achievable.
- The 0.4 s lag peak is about what a 250 ms hold plus Tokyo→London transit produces. It may be takers' delayed orders moving the book, not slow market makers.

## Shadow service (built 2026-11-11, commit `e6ecc84`)
- `shadow_rec.py rec`: no keys, no orders.
  - Records Binance spot and USD-M aggTrade for BTC/ETH/SOL/XRP/DOGE.
  - Records the UP token's top of book for every 5m and 15m window, with local and exchange timestamps.
- `shadow_eval.py eval` / `report`: replays in Polymarket exchange time.
  - `tokyo`: sees a book d50 ms old; the order lands d10 + 10 ms later (d = measured Polymarket→recorder delay).
  - `colo-X`: a box beside the CLOB, fed by a Tokyo relay X ms faster than the public path.
  - Every order waits `--taker-delay-ms` (default 50) before matching at the standing ask.
  - Frozen from June–July: k = 0.65, θ = 0.08, any time in the window, first fill per market, held to settlement, fee 0.07·p(1−p).
  - Reports $/day by asset × timeframe × scenario, colocation uplift paired by day, size shown at fill, θ sensitivity, best-fit k.
- Colocation, structurally: the signal starts in Tokyo and the CLOB is in London, so every setup pays the Tokyo→London transit. A colocated box saves only the difference between the public path (~120 ms one way) and a faster relay, plus a fresh book. Expect 0–20 ms; the shadow report prices it.

## Setup of the June–July study
- **Code:** `leadlag.py` (btc → extract → stats), branch `research/same-token-walkforward`.
- **Data:** Polymarket top of book 2026-06-01..07-31, 17,343 markets; Binance USD-M aggTrades on a 100 ms grid; holdout from 2026-07-22.
- **Fair value:** p_up = N(k · ln(S_t/S_0) / (σ√τ)), σ from the trailing 30 min, k = 0.65 fit on dev days.
- **Taker test:** IOC at the ask seen at the signal, misses if the ask is higher on arrival; ≥ 5 shares shown; first fill per market; rolling 14-day walk-forward.
- **Latency column = time from the Binance trade to matching.** It does not include the exchange hold.

## Results: futures signal, 61 days
- **Settlement rule:** close vs open. Binance close agrees with the winner 96.6% of the time (75.6% when the move is < 1 bp); Binance TWAP agrees 82.1%.
- **Lead-lag:** correlation peaks at +0.4 s before the holdout (0.24) and in it (0.30); 0.4 s on 58 of 61 days.
- **Taker test:**

| Time to match | Walk-forward, before holdout (37 days) | Walk-forward, holdout (10 days) | Frozen pick, dev / holdout ¢/share | Grid positive: dev / holdout |
|---|---|---|---|---|
| 100 ms | +$944 | +$107, CI [−10.4, 32.1] | 3.07 / 0.99 | 21% / 11% |
| 150 ms | +$847 | +$62, CI [−14.7, 27.8] | 2.73 / 1.09 | 17% / 7% |
| 250 ms | +$440 | −$26 | 2.02 / 0.17 | 17% / 7% |
| 500 ms | +$267 | −$72 | 1.36 / −0.61 | 8% / 1% |
| 1,000 ms | −$97 | −$81 | 1.42 / −1.95 | 4% / 0% |

- **Walk-forward at 150 ms by week** (not reachable in that period): 2.34, 0.31, 0.91, 3.61, 0.91, 1.69, 0.79 ¢/share; positive every week, no trend.

## Timing and latency (2026-11-11)
- **Recorder delay (vendor data):** receipt − Polymarket timestamp +8.5 ms median, so the lag is real.
- **Geography:** Polymarket's primary servers are in eu-west-2 (London); Binance's matching engine and the EC2 box are in AWS Tokyo.
- **Feed delay from the box (p50 / p90 / p99):** spot aggTrade 4 / 14 / 22 ms; USD-M bookTicker 4 / 37 / 106 ms; USD-M aggTrade 5 / 152 / 153 ms.
- **Polymarket:** keep-alive round trip to `clob.polymarket.com/time` 241 ms; order path about 125–140 ms before the exchange hold.
- **Binance USD-M WS:** since 2026-04-23, `@aggTrade` is served only under `wss://fstream.binance.com/market/...`.

## Open
- Confirm today's taker delay on these markets and set `--taker-delay-ms` to match.
- Run the shadow for at least two weeks before reading $/day; the paired colocation uplift settles faster.
- Measure the AWS Tokyo→Dublin/London one-way time to pick the right `colo-X` column.
- k for ETH/SOL/XRP/DOGE and for 15m is assumed 0.65; the report prints the best fit.
- The spot-signal 61-day run was never read; it has the same taker-delay problem.
