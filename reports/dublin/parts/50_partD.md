## 5. Part D: own ideas

| # | Idea | Plan | Result |
|---|---|---|---|
| D6 | Deribit-implied **touch** probability vs Polymarket daily touch markets (DT1) | `frozen/DT1_plan.json`, `DT1_pick.json` | **Not at the bar.** November validation +24.52¢/share [+2.74, +41.77] on 38 trades, but that was mostly the trend: on the flat months before (DT1b, Sep–Oct, registered and read once) the rule makes **+3.92¢ [−0.25, +8.03] on 257 trades, 47% of event-days positive**. `SUB-BAR` shadow. Details below |
| D1 | Deribit-implied probability vs Polymarket daily strike markets (DV1) | `frozen/DV1_plan.json`, `DV1b_plan.json` | **Not passed, and closed as an edge by the out-of-regime read:** Sep–Oct −5.33¢ [−11.24, +0.58] on 113 trades; the model's log-loss is worse than the market's. Its `SUB-BAR` shadow keeps running as a spread recorder. Details below |
| D7 | "Upside is overpriced on the daily crypto markets" (pattern seen in the Sep–Dec samples) | `frozen/B1_plan.json` | **Closed for the above-K markets by an out-of-sample read:** buying No on every market 24 h out in June–August (BTC +7%, ETH +23%) made −3.18¢ [−9.15, +2.91] on 157 trades; Yes was underpriced by 2¢. The pattern was each sample's drift |
| D2 | Perp continuation after the R-D3 burst (D2P) | `frozen/D2P_plan.json` | **Closed at dev, 0 of 24 cells** (§2). The burst is fully in Binance's price one second later: what R-D3 earns on paper is a Polymarket quote that has not moved, not a forecast |
| D3 | Funding carry with a Lighter leg (D3F) | `frozen/D3F_plan.json` | **Closed at dev, 0 of 24 cells** (§2) |
| D4 | 1h/4h TWAP series | model written only (`~/hourly-rec` not read) | See below |
| D5 | Head start against the TWAP strike before the open | `frozen/W6_plan.json` | Came out of the wallet scout; **failed validation** (§4) |

### D6 / DT1: daily touch markets ("What price will Bitcoin hit on <date>?") against Deribit
- **Where it came from:** the wallet scout. The public crypto leaderboard's real winners put 50–100% of their dollars into touch markets (§4). Each event has 14–16 strikes, reach and dip, resolves Yes at the first Binance 1m high or low through the strike within the ET day, trades about $1.3M a day on BTC, and charges 0.01·p(1−p).
- **Data:** 1,110 markets, 11-01..12-07 (Gamma, CLOB price history at 10-minute steps), the Deribit option trades and Binance 1m candles (with highs and lows). 1,199 samples at 20 / 16 / 12 / 8 / 4 / 2 h before the end with the price between 5¢ and 95¢ and the strike not yet touched. Dev = 48 event-days, validation = 26.
- **Model:** touch probability of a log-normal path, vol from recent Deribit trades near the strike (same vol code as DV1).
- **As frozen:** every one of the 18 dev cells is positive (+1.5 to +46.6¢/share); none has 150 trades. Forecast test on validation: the blend's log-loss is 0.0476 below the market's, 90% CI [−0.0988, −0.0007], so it passes. Rule cell (gap ≥ 5¢ at 20 h; picked among cells with ≥ 50 dev trades, see `DT1_pick.json`): dev +21.13¢ [+7.92, +33.74] on 52 trades; **validation, read once, +24.52¢ [+2.74, +41.77] on 38 trades**, 53% of event-days positive.
- **What I found wrong with my own test after the read.** The Polymarket price point is on average 10 minutes older than the spot price the model used (up to 20). That favours the model. With both taken at the price point's timestamp (post-hoc, same code, `DT1_SYNC=1`):
  - forecast test, validation: −0.0286 [−0.0818, +0.0199]: **no longer significant**;
  - the frozen cell: dev +10.38¢ [−2.55, +25.39] on 33 trades, validation +31.53¢ [+7.32, +48.61] on 27;
  - one trade per market at the first gap ≥ 3¢: dev +7.70¢ [+0.53, +14.97] on 161 trades, validation +12.69¢ [+4.13, +21.11] on 122 (62% of event-days positive); at ≥ 5¢: +9.23¢ [+0.14, +18.93] on 88 and +14.21¢ [+1.27, +27.15] on 72.
- **The split that decides how to read it** (post-hoc table below): the profit is the **dip-Yes buys**, +15.0¢ on 102 trades (dev) and +17.2¢ on 74 (validation). Over the same weeks every dip sample resolved 14.7¢ and 12.7¢ above its price, so buying any dip blindly made about the same. The model's **reach-Yes buys lost** 9.2¢ and 7.3¢ (23 and 20 trades); reach-No buys made +0.2¢ and +17.3¢. The model did lean the right way (it put dips 3¢ above the market and reaches level with it, which is what the options' downside skew says), but a 30% fall in five weeks is enough to explain the result without it.
- **Why it is not a candidate.** (1) Under 150 trades in every frozen cell. (2) One regime, one direction, as above. (3) Skewed payoff (paid 23–35¢, won 33–59%): event-days positive near 50%, bar 60%. (4) Mid + 1¢ is assumed; tonight's live quotes near the money are 1¢ wide. (5) The forecast test passes only with the stale price points.
- **DT1b, the out-of-regime test (frozen `DT1b_plan.json`, read once):** the rule registered for the shadow (first gap ≥ 5¢ per market, model and price at the same timestamp) on the 1,830 markets of 09-01..10-31, when BTC went from $78.7k to $77.5k. **+3.92¢/share [−0.25, +8.03], 257 trades, 36% won at a mean price of 32¢, 47% of 111 event-days positive: fails the bar** (lower bound not above 0, days under 60%). At ≥ 3¢: +3.87¢ [+0.65, +7.12] on 414 trades, 57% of days. The model's log-loss equals the market's (−0.0021 [−0.0102, +0.0057]); the blend with November's coefficients is worse than the market (+0.0132).
- **So:** November's +21 to +25¢ was mostly the fall. What is left is about +4¢ a share before the real spread, not significant at the registered threshold. One pattern holds in both regimes and is not the model's doing: dip strikes resolved above their price (+5.8¢ in Sep–Oct, +13 to +15¢ in November) and reach strikes below it (−4.3¢, −6 to −9¢). The crowd pays up for upside touches and underpays downside ones, or both samples drifted down; the shadow's `quote` rows will show which (see docs/shadows.md).

@@table dt1b

- **What would make it real:** the same sign in a flat or rising week, and on reach strikes. Live tonight the pattern is still there: Polymarket's touch prices sit below the option-implied touch probability on the near strikes, most early in the day. Live at 00:53 UTC with 4 h left: ETH dip to 1,400: model 17.5%, market 11 / 12¢; BTC dip to 46k: model 8.7%, market 4 / 5¢.
- **Next:** shadow `dt1-SUB-BAR` (real bid/ask each minute; paper trades at the real ask, filled at +1 s). Read as registered in `docs/shadows.md`: first signal per market with a gap ≥ 5¢, 150 settled fills or 2027-01-31.

@@table dt1_dev

Validation, read once (frozen version):

@@table dt1_val

Post-hoc check with model and market price at the same timestamp (dev, then the validation cell):

@@table dt1_sync_dev

@@table dt1_sync_val

@@table dt1_split

### D1 / DV1: daily "Bitcoin above K" and "Ethereum above K" markets against Deribit
- **Why here:** these markets resolve once a day (17:00 UTC, Binance 1m close), trade $0.1–1.8M per event, charge 0.01·p(1−p), and are priced over hours, not milliseconds. The live quotes seen tonight are 1–2¢ wide near the money.
- **Data:** 836 markets resolving 11-01..12-08 (Gamma), Polymarket price history at 10-minute steps, 627k Deribit option trades (public history), Binance 1m candles. 599 samples at 24 / 12 / 6 / 3 / 1 h before resolution with the Polymarket price between 5¢ and 95¢. Dev = events to 11-24 (368 samples, 48 event-days), validation = 11-25..12-08 (231 samples, 27 event-days).
- **Model:** N(d2) with the implied vol of recent Deribit trades near the strike, total variance interpolated between the two expiries around 17:00 UTC. No smile-slope term.
- **Forecast test (the bar for a forecasting model): not passed.** On validation the blend of model and market has a log-loss 0.0153 lower than the market's, 90% CI [−0.0509, +0.0221]. The model alone is better than the market at 24 h and 12 h and worse at 6 h and 3 h.
- **Rule test: no cell reaches 150 trades.** Dev cell with the highest lower bound (gap ≥ 5¢, 3 h before): +13.13¢/share [+3.23, +22.45] on 44 trades. Validation, read once: +10.23¢ [−2.09, +22.29] on 21 trades.
- **The catch:** BTC fell from about $67k to $47k over the sample. Buying No on every sample made +8.46¢ (dev) and +6.17¢ (validation) a share. 68–70% of the rule's trades are No buys, and its Yes buys lost 7.3¢ on dev (and made 10.8¢ on validation, 39 trades). Most of the measured edge is the trend, not the model.
- **Also assumed, not measured:** a 1¢ half-spread, and that the history's price is a mid one can trade around.
- **Same staleness flaw as DT1:** the Polymarket point is up to 20 minutes older than the spot used; not re-run, since the trend already explains the result.
- **DV1b, the out-of-regime test (frozen `DV1b_plan.json`, read once):** the rule registered for the shadow (first gap ≥ 5¢ per market, model and price at the same timestamp) on 1,342 markets resolving 09-01..10-31. **−5.33¢/share [−11.24, +0.58], 113 trades, 52% of event-days positive: fails.** Its Yes buys lost 10.9¢, its No buys made 0.8¢. The model alone is worse than the market: log-loss +0.0162 [+0.0057, +0.0269]. A plain N(d2) with strike-local vol does not beat this market; November was the trend.
- **What the flat months show instead:** Yes was overpriced by 5.6¢ on average, and buying No on every sample made +4.45¢/share. See D7.

@@table dv1b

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

### D7: "upside is overpriced on the daily crypto markets": a pattern in Sep–Dec, closed by June–August
| Sample | Market type | Outcome − price, upside leg | Downside leg | Blind trade against the crowd |
|---|---|---|---|---|
| **Jun–Aug (BTC +6.7%, ETH +23%), read once as B1** | above K | **Yes: +2.0¢** | — | **buy No on every market: −3.18¢/share [−9.15, +2.91], 157 trades** |
| Sep–Oct (BTC $78.7k → $77.5k) | above K | Yes: −5.6¢ | — | buy No on every sample: +4.45¢ |
| November dev / validation (BTC −30%) | above K | Yes: −9.6¢ / −7.3¢ | — | +8.46¢ / +6.17¢ |
| Sep–Oct | touch | reach: −4.3¢ | dip: +5.8¢ | not computed |
| November dev / validation | touch | reach: −6.3¢ / −8.7¢ | dip: +14.7¢ / +12.7¢ | buy No on every sample: −7.1¢ / −3.8¢ (dips dominate) |

- **What I saw first:** in every sample read up to 02:10 UTC, upside outcomes resolved below their price. That looked like a long bias of the crowd.
- **The test (frozen `B1_plan.json`, no parameter, months never looked at):** buy No on every above-K market priced 20–80¢, 24 h before resolution, at mid + 1¢. June–August, 1,974 markets, 157 trades: **−3.18¢/share [−9.15, +2.91], No won 46%, 48% of event-days positive. Fails.** In those rising months Yes was *under*priced by 2¢.
- **What decides these markets is the day's direction:** on days the coin rose the trade lost 35.9¢, on days it fell it made 38.5¢. The price is fair on average; each of my samples simply had a drift.
- **Consequence for DT1 and DV1:** the tide that carried them in November is not a standing bias. DT1's +3.9¢ on the flat months is what is left, and the touch asymmetry in that sample (dips +5.8¢, reaches −4.3¢) has no out-of-sample month to test it: daily touch events start in late August. It stays a forward benchmark in the shadow read (B2), with a low prior.

@@table b1
