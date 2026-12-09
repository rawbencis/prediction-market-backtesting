## 5. Part D: own ideas

| # | Idea | Plan | Result |
|---|---|---|---|
| D1 | Deribit-implied probability vs Polymarket daily strike markets (DV1) | `frozen/DV1_plan.json` | **Not passed; best lead of the night, now a `SUB-BAR` shadow.** Details below |
| D2 | Perp continuation after the R-D3 burst (D2P) | `frozen/D2P_plan.json` | **Closed at dev, 0 of 24 cells** (§2). The burst is fully in Binance's price one second later: what R-D3 earns on paper is a Polymarket quote that has not moved, not a forecast |
| D3 | Funding carry with a Lighter leg (D3F) | `frozen/D3F_plan.json` | **Closed at dev, 0 of 24 cells** (§2) |
| D4 | 1h/4h TWAP series | model written only (`~/hourly-rec` not read) | See below |
| D5 | Head start against the TWAP strike before the open | `frozen/W6_plan.json` | Came out of the wallet scout; **failed validation** (§4) |

### D1 / DV1: daily "Bitcoin above K" and "Ethereum above K" markets against Deribit
- **Why here:** these markets resolve once a day (17:00 UTC, Binance 1m close), trade $0.1–1.8M per event, charge 0.01·p(1−p), and are priced over hours, not milliseconds. The live quotes seen tonight are 1–2¢ wide near the money.
- **Data:** 836 markets resolving 11-01..12-08 (Gamma), Polymarket price history at 10-minute steps, 627k Deribit option trades (public history), Binance 1m candles. 599 samples at 24 / 12 / 6 / 3 / 1 h before resolution with the Polymarket price between 5¢ and 95¢. Dev = events to 11-24 (368 samples, 48 event-days), validation = 11-25..12-08 (231 samples, 27 event-days).
- **Model:** N(d2) with the implied vol of recent Deribit trades near the strike, total variance interpolated between the two expiries around 17:00 UTC. No smile-slope term.
- **Forecast test (the bar for a forecasting model): not passed.** On validation the blend of model and market has a log-loss 0.0153 lower than the market's, 90% CI [−0.0509, +0.0221]. The model alone is better than the market at 24 h and 12 h and worse at 6 h and 3 h.
- **Rule test: no cell reaches 150 trades.** Dev cell with the highest lower bound (gap ≥ 5¢, 3 h before): +13.13¢/share [+3.23, +22.45] on 44 trades. Validation, read once: +10.23¢ [−2.09, +22.29] on 21 trades.
- **The catch:** BTC fell from about $67k to $47k over the sample. Buying No on every sample made +8.46¢ (dev) and +6.17¢ (validation) a share. 68–70% of the rule's trades are No buys, and its Yes buys lost 7.3¢ on dev (and made 10.8¢ on validation, 39 trades). Most of the measured edge is the trend, not the model.
- **Also assumed, not measured:** a 1¢ half-spread, and that the history's price is a mid one can trade around.
- **Next:** shadow `dv1-SUB-BAR` logs the real bid/ask every minute and takes the rule's trades on paper at the real ask (docs/shadows.md). A rising week is what separates the model from the trend.

@@table dv1_dev

Validation (cell read once):

@@table dv1_val

### D4: the model to fit at the H1 dev read (~12-16), written without reading `~/hourly-rec`
- **Settlement:** Up if TWAP60(end) ≥ TWAP60(start), where TWAP60 is the mean price of the preceding 60 s.
- **State at time t in the window:** S_t (Binance or Chainlink spot), K = TWAP60 at the start (known from `feeds-rec` `twap60`), τ = time to the end.
- **Fair value:** for τ > 60 s, P(Up) = Φ(ln(S_t / K) / (σ √(τ − c))). The final print is the average of the last 60 s; the average of a random walk over 60 s has the variance of a point price 40 s before the end ((τ − 60) + 60/3 = τ − 40), so c ≈ 40 s; fit c in [30, 50]. Inside the last 60 s, use the running average with the unknown remainder set to S_t, and the remaining variance of that average.
- **σ:** realised vol from 120 s Binance returns over the previous 2 h, scaled by an hour-of-day factor. Never from 1 s Chainlink returns (they are smoothed ×5.8).
- **Head start:** S at the open differs from K whenever the price moved in the minute before; it is already inside ln(S_t / K), so no drift term is added.
- **Test at the read:** log-loss of the model against the book mid on the dev days, by time left (first quarter, middle, last 5 min, last 60 s). A taker cell is selectable only where the model beats the mid on log-loss with the 90% CI excluding 0. W6 tonight says the 15m book already prices the head start at the open; the expectation for 1h/4h is the same.
