# BTC 5m up/down research: findings

Data for all studies: top-of-book Parquet, 2026-06-01 to 07-31 (61 days, about 17,300 markets). Winners come from the Gamma API. Code: `rawbencis/prediction-market-backtesting`, branch `research/same-token-walkforward`.

**Overall (2026-11-06, updated 2026-11-12):**
- The Polymarket price is well calibrated, and it already reflects BTC spot at 1-second resolution.
- Maker entries are adversely selected.
- No tested strategy has an edge at the latency reachable in June–July.
- **Study 4 exception:** a token's first-ever late breakout keeps running for about a second. It's worth +4–5¢/share at 0–250 ms, about +1.5¢ at 500 ms, and nothing by 2 s. It's a latency edge, the same family as the lead-lag study. A frozen rule now goes to the shadow recorder for fresh data.

---

## Study 4: Taker calibration by price and time left

**Verdict (2026-11-12):**
- **Fixed-time calibration: no edge.**
- **Late first-ever crossings: a real but latency-bound momentum effect.** It passed the pre-registered rule at 250 ms. At the ~500 ms reachable in June–July it falls to +1.5¢/share (CI 0.3 to 2.7) with unlimited-price fills, and to nothing with IOC limits within 2¢. Not tradeable as backtested. Today's 50 ms taker hold may change that, so it goes to the shadow recorder under a frozen rule.

### Question
Does a token's win rate beat its ask by more than the taker fee in any price bucket, at a fixed time left or at the moment the token first crosses 60/70/80¢? Example: a 70¢ token at 240 s that wins 76% of the time.

### Fee (Polymarket docs, checked 2026-11-06)
- Crypto taker fee = shares × 0.07 × p × (1 − p). Maker fee 0, plus a 20% maker rebate.
- Taker breakeven win rate = p + 0.07·p(1 − p): 60¢ → 61.7%, 70¢ → 71.5%, 80¢ → 81.1%, 90¢ → 90.6%.

### Method
- **Snapshots:** every 10 s; the primary points are 60/120/180/240/270/290 s. **Crossings:** the first time a token's ask rises through 600/700/800 milli after being below, split by the minute of the crossing.
- **Decision and fill:** decide on the quote at ts and bucket by that ask (5¢ buckets). Fill at the ask in force at ts + 250 ms, with ≥ 5 shares shown.
- **Valid quote:** both books valid and mirrored; otherwise the record is censored and reported per cell.
- **Net edge per share:** 1000·won − a1 − fee(a1). Day-cluster bootstrap 90% CI. Frozen holdout from 2026-07-19. Jun 1–3 sensitivity.
- **Pre-registered rule:** candidate = n before the holdout ≥ 300, CI lower bound > 0, censored < 5%. Confirmed = holdout n ≥ 100 and holdout net ≥ +1.0¢. The candidate count should beat the ~5% false-positive rate.
- **Power check (synthetic):** a planted +8pp edge at 70–75¢ was detected (+3.9¢) and confirmed (+5.3¢). A noise cell failed the holdout.

### Results, stage 1 (61 days, 17,304 markets, 1.08M records; censored 0.1%, size < 5 shares 1%)
- **Fixed snapshots: no candidate at any primary second.** Prices are calibrated within about 1–2pp, and the fee makes nearly every cell negative.
  - The example cell (70–75¢ at 240 s): ask 71.9¢, wins 70.3%, net −3.0¢ (CI −5.1 to −0.8).
  - Buying every favourite at a snapshot: −0.3 to −1.3¢ before the holdout, −0.1 to −2.2¢ in it. Every longshot: −2.0 to −3.4¢.
  - Favourite–longshot tilt near expiry: at 290 s, 20–50¢ tokens win 4–8pp less than their ask. The mirrored favourites win 1–4pp more, but their CIs span 0 after the fee.
- **Late crossings (fill at 250 ms): all 3 candidates, all confirmed.**

| Cell | n before / holdout | Ask | Win | Net before holdout (CI) | Net in holdout (CI) |
|---|---|---|---|---|---|
| First cross 60¢, last minute | 843 / 194 | 60.8¢ | 67.3% | +4.9¢ [2.0, 7.9] | +3.7¢ [0.8, 6.5] |
| First cross 70¢, last minute | 1,851 / 439 | 71.6¢ | 75.6% | +2.6¢ [0.7, 4.7] | +3.5¢ [0.5, 6.6] |
| First cross 80¢, last minute | 3,270 / 816 | 80.3¢ | 82.6% | +1.2¢ [0.1, 2.5] | +1.4¢ [0.1, 2.6] |

  - The same crossings in minutes 0–3 are negative or span 0.
  - The 5% false-positive baseline (26.8 cells) assumes a null of net = 0. A calibrated market has net ≈ −fee, so these three aren't noise.

### Results, stage 2: stress tests (`calib_late.py`, 452k crossing records; all days, explanatory, since the holdout was already used)
**Latency decay** (first-ever crossing in the last minute, net ¢/share, unlimited-price fill):

| Cross | 0 ms | 250 ms | 500 ms | 1,000 ms | 2,000 ms |
|---|---|---|---|---|---|
| 60¢ | +4.6 [2.4, 7.1] | +4.7 [2.2, 7.3] | +2.0 [−0.3, 4.4] | +1.5 [−0.7, 3.9] | +0.3 |
| 70¢ | +3.7 [2.1, 5.5] | +2.8 [1.1, 4.6] | +1.5 [−0.2, 3.2] | +1.4 [−0.3, 3.1] | +0.9 |
| 80¢ | +1.2 [0.2, 2.4] | +1.3 [0.3, 2.3] | +0.6 [−0.4, 1.6] | +0.1 | −0.3 |

- **IOC limits kill it.** With a limit at the crossing ask (+0/1/2¢), only 38–62% fill, and the fills are the ones where the ask fell back. At 500 ms: 60¢ +0.7 to +2.2¢, 70¢ −1.1 to +1.1¢, 80¢ +0.3 to +0.5¢, every CI spanning 0. The profit sits in the trades that keep running, so you have to pay up.
- **Only first-ever crossings work.** Any crossing inside the last minute (including re-crossings after whipsaws) loses −0.4 to −0.9¢ at every x, and most of those CIs are below 0. Mid-based first crossings are similar to ask-based ones, at about +2¢ for 60–65¢.
- **Timing within the last minute is uneven.** The edge is concentrated at 260–280 s (+3 to +7¢ for x = 55–75¢, all CIs > 0) and in the final 5 s for 75–85¢ (+2.6 to +4.8¢). 240–260 s and 280–295 s are flat. This was chosen after seeing the data and the events overlap, so treat it as exploratory only.
- **It isn't a thin-book artifact.** The edge sits where the spread is 1–3¢ (70¢: +3.4¢ [0.7, 6.0]), not where it is wider than 3¢ (+0.5¢). Wider spreads are 63% of events.
- **Size shown at fill:** median 59–73 shares, p10 about 10, p90 about 400.
- **Month split (500 ms):** June is weaker than July at every x: 70¢ +0.5¢ vs +2.5¢; 80¢ 0.0¢ vs +1.2¢.
- **One trade per market** (first-ever crossing of any x in 60–80¢ after 240 s, 500 ms, unlimited price): +1.49¢ [0.31, 2.66], 70 trades/day, about $5/day at 5 shares. With an IOC +1¢ limit: +1.43¢ per fill [−0.05, 2.95], 52% filled.

### Mechanism
A token reaching a new high for the window in the last minute marks a fresh BTC move near the opening price. The book needs about a second to reprice: the move continues for 0.5–1 s, then the edge is gone. That fits the lead-lag study (book lags Binance by about 0.4 s plus the taker hold) and Study 2 (maker bids at flips are picked off by this flow). It's a speed edge, not a mispricing.

### Frozen rule for fresh data (set 2026-11-12, before any shadow data is read)
- **Market:** BTC 5m, primary. Other assets and 15m are exploratory.
- **Trigger:** the first time in a window that a token's ask reaches ≥ x for some x in {60, 65, 70, 75, 80}¢ that it had never reached earlier in the window, at ≥ 240 s. Only the first such trigger per market.
- **Order:** FAK buy 5 shares, price cap = trigger ask + 5¢. Diagnostics: cap 99¢ and cap +2¢.
- **Latency:** the shadow `tokyo` scenario with measured delays and today's taker hold. Also report `colo-X`.
- **Pass:** ≥ 14 days, ≥ 500 trades, net per fill ≥ +1.0¢ with day-bootstrap 90% CI lower bound > 0, and positive per attempt.
- **Kill:** CI upper bound < +1.0¢ after 14 days.

### Code
`calibration.py`, `test_calibration.py` (8 tests), `calib_late.py`, `test_calib_late.py` (2 tests). Branch `research/calibration` (local, not pushed; copied to `~/pair-gap-scan` on the box), commits `ada6cb4` and `0ddf050`.

---

## Study 3: BTC spot overlay (does Binance BTC add information?)

**Verdict (2026-11-06): no. BTC features add nothing beyond the Polymarket price at any point in the market, so a model overlay can't confirm a side. Stage 2 (overlay on flip bets) was not built.**

### Method
- **BTC data:** Binance public 1 s BTCUSDT klines (data.binance.vision), June–July 2026.
- **Snapshots:** every 10 s per market. Each records the last valid Polymarket UP mid and BTC features known at that instant (last completed kline):
  - `z`: log distance from the opening price ÷ (per-second vol over 300 s × √seconds left);
  - 5/15/30/60 s momentum, scaled by volatility.
- **Models:** logistic, refit daily on the previous 14 days. **A** = logit(mid) and its interaction with time left; **B** = A + BTC features.
- **Scoring:** out-of-sample log-loss and Brier, with a day-bootstrap 90% CI, and a frozen 10-day holdout. Plus a diagnostic taker test (buy when pB − ask − fee > θ).
- **Code:** `btc_overlay.py` (fetch → snap → eval).

### Results (about 286k dev and 72k holdout snapshots)
- **B vs A log-loss gain per snapshot:** −0.0001 in dev (CI −0.0005 to 0.0003) and −0.0001 in the holdout (CI −0.0006 to 0.0003). Every 60-second bucket has a CI spanning 0.
- **The raw mid is already calibrated.** Log-loss: mid 0.5041 vs model A 0.5041 (holdout), so there's no favourite/longshot bias to exploit.
- **Taker test:** θ = 0.02 made +1.6¢/trade in dev (CI barely > 0), then −0.75¢/trade in the holdout. Other θ values had CIs spanning 0.

### Not covered
- Sub-second lead-lag (1 s klines, 10 s snapshots). That is a latency-infrastructure race, not a modeling edge.
- Chainlink (the settlement source) vs Binance basis.
- Binance order-book or trade-flow features (those need Telonex data).

---

## Study 2: Favourite-flip counting with maker entries

**Verdict (2026-11-06): no edge on either side at any flip count. The market prices the flip statistics correctly, and maker fills are adversely selected.**

### Question
- A side is the **favourite** at threshold X when its mid is ≥ X. Episode k is the k-th time the favourite side changes.
- How often does a market flip 0, 1, 2, 3 or 4+ times?
- At the k-th flip, is it profitable to buy the new favourite or the underdog?

### Method
- **Entry:** maker only. After 250 ms, rest a buy at the chosen side's best bid.
- **Fill:** only when that side's ask trades **below** the limit (≥ 5 shares) within the lifetime: 10, 30 or 60 s, or until close.
- **Exit:** held to settlement.
- **Costs:** fee 0; rebates not counted.
- **Dark close:** a resting bid on a losing side whose book goes dark into the close counts as filled.
- **Walk-forward:** over (X, k, side, crossing-time bucket, lifetime), 1,320 candidates; 14/7-day train/validation, frozen 10-day holdout.
- **Code:** `favourite_flips.py` (extract → stats → wf).

### Flip statistics (share of markets)
| X | 0 | 1 | 2 | 3 | 4+ |
|---|---|---|---|---|---|
| 0.60 | 0.3% | 41% | 26% | 15% | 18% |
| 0.65 | 0.3% | 52% | 27% | 12% | 9% |
| 0.70 | 0.4% | 62% | 25% | 9% | 4% |
| 0.75 | 0.4% | 71% | 21% | 6% | 2% |
| 0.80 | 0.5% | 79% | 17% | 3% | 0.6% |

- **P(another flip | k flips so far) at X = 0.70:** k=1: 38%, k=2: 33%, k=3: 30%, 4+: 28%.
- **"Settles with the last favourite": about 99% at every X.** This is nearly true by definition, so it can't be used to bet.

### Betting results (maker at bid, per share)
Example: X = 0.70, 60 s lifetime.

| Flip k | Side | Avg limit | Fill rate | Wins if filled | Wins if not filled | EV per fill |
|---|---|---|---|---|---|---|
| 1 | Favourite | 0.709 | 77% | 67.0% | 88.4% | −3.9¢ |
| 1 | Underdog | 0.277 | 88% | 24.9% | 50.5% | −2.8¢ |
| 2 | Favourite | 0.712 | 74% | 66.4% | 95.0% | −4.8¢ |
| 2 | Underdog | 0.266 | 92% | 22.6% | 67.7% | −3.9¢ |
| 3 | Favourite | 0.712 | 68% | 65.1% | 97.0% | −5.8¢ |
| 3 | Underdog | 0.260 | 92% | 20.6% | 69.1% | −5.4¢ |

- Every cell is negative, and the 90% CIs exclude zero.
- 0 of 1,064 time-bucketed cells with ≥ 200 fills have a CI above zero.
- **Walk-forward:** the frozen pick made +$1.40 over 75 trades in the holdout, with a CI spanning 0. 14% of the grid was positive in the holdout.
- Every fixed baseline lost in the holdout.

### Why it fails
- **Calibrated price:** the favourite wins about as often as its price says.
- **Adverse maker fills:** the favourite's win rate drops from 88–97% when unfilled to 65–67% when filled.
- **Rebates are too small:** at most about 0.3¢ per share, against losses of 3–6¢.

---

## Study 1: Same-token maker round trip

**Verdict (2026-11-06): no edge.**

### Strategy
After a token's mid crosses `x` (e.g. 70¢) in the first 240 s:
1. Rest a maker buy at `b` on the same token.
2. If filled, rest a maker sell at `s`.
3. Hold anything unexited to settlement.

Grid: 1,736 candidates. Code: `same_token_wf2.py` (prep → settle → grid → wf).

### Data-quality lessons (apply to any study on this data)
- About 2.3% of events are transient crossed or locked books (median under 1 ms). Skip them; don't let them censor trades.
- Long invalid stretches cluster where a token collapses, so censoring is **informative**. Dropping censored trades made 96% of the grid look profitable. Use `--resume`.

### Results (`--resume`)
| | Before holdout (27 days) | Holdout (10 days) |
|---|---|---|
| 70/30/70, 60 s | −$153, 404 trades, CI < 0 | −$63, 175 trades, CI < 0 |
| Walk-forward selection | −$7 (cash 17/27 days) | −$0.75, 50 trades, CI spans 0 |

**Mechanism:** the resting bid fills in only 2–6% of triggered markets, mostly on collapsing tokens.

---

## Limits (all studies)
- Quote-proxy fills; no queue position or trade prints.
- One 61-day regime (Jun–Jul 2026).
- Rebates not modeled.
- 1 s BTC resolution.
