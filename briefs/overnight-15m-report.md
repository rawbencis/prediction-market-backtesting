ubuntu@ip-172-31-25-97:~$ ls -la ~/reports/ | tail -5
cat ~/reports/2026-11-18-15m.md
cd ~/overnight-wt && git log --format='%h %ci %s' research/overnight-1116..research/overnight-1117
ls -la frozen/
-rw-rw-r--  1 ubuntu ubuntu 12941 Nov 17 17:26 2026-11-17-f7i-latency-v1.md
-rw-rw-r--  1 ubuntu ubuntu 35508 Nov 17 17:26 2026-11-17-f7i-latency.md
-rw-rw-r--  1 ubuntu ubuntu 43838 Nov 17 05:07 2026-11-17-overnight.md
-rw-rw-r--  1 ubuntu ubuntu 28714 Nov 18 03:54 2026-11-18-15m.md
-rw-rw-r--  1 ubuntu ubuntu  7287 Nov 17 22:15 2026-11-18-live-scenario.md
# 15-minute up/down markets — overnight 2026-11-17 → 18 (Dublin box)

_Status: FINAL, 2026-11-18 ~04:00 UTC._

Code: `~/overnight-wt`, branch `research/overnight-1117` (from `research/overnight-1116`), local commits only. Scenarios: **live** (book +9 ms; post +55 if the BTC best bid/ask were unchanged for 1 s, else +190; cancel +90, never before order-on-book + 90; taker hold 150; pess queue) as primary, **dublin** (+9 / +22 / +21 / 50) beside it. Fill model: dsim strict (a print through our price fills at most its own size), pess queue. Data: development 2026-11-14 (from 09:22) – 2026-11-16, read cap `PMLAT_MAXDAY=2026-11-16`; holdout 2026-11-17 not opened for 15m. Every job: `systemd-run --user --scope -p MemoryMax=800M -p CPUQuota=80% nice -n 19`, one at a time, none 00:12–01:10 UTC. No orders, no credentials, no services touched, no R-D3/4/5 results read, no Binance data.

## 1. Verdict
1. **Nothing on BTC 15m is worth real orders at `live` speed.** No maker rule tried has a positive 1 s markout or a settle CI above 0. That covers ≈ 216 dev cells over 12 families. Both frozen holdout checks on 11-17 fail.
2. **The 15m book is easier to rest in but no easier to profit from.** A joined level is passed in 1.0 s (vs 0.33 s on 5m), but resting fills are adversely selected: −0.9 to −1.5¢ at 1 s at any speed. That is 3–5× the 0.25–0.35¢ rebate.
3. **The one real effect is a speed effect we don't have.** F7i-A at Dublin-median speed earns +1.1¢ at 1 s on 15m (a third of its 5m size). At `live` speed (post +190 ms) it turns negative, on dev and on the 11-17 holdout.
4. **Leads exist but don't pay.** The alt books lead BTC 15m by ~310 ms, enough for a 190 ms order, but only ~25% of alt moves follow through. BTC 15m moves before BTC 5m, not after.
5. **The census makers who do earn on 15m (~+3¢/$) can't be copied by our sim.** Every simulated version of their "always at the best bid" behaviour loses. The likely gap is queue position from being permanently present, which only live orders can measure.

## 2. Part 1 — how fast is the 15m book? (BTC 5m beside it; dev 11-14..16)

### Book anatomy by minutes left (1-s samples; prints per minute per window; dev days 2026-11-14, 2026-11-15, 2026-11-16)

| tf | minutes left | spread ¢ p10/50/90 | share <= 1¢ | min(best sizes) p10/50/90 sh | prints/min | print size p50/p90 sh |
|---|---|---|---|---|---|---|
| 5m | 0-1 | 1.0/1.0/3.0 | 0.81 | 5/69/483 | 177.7 | 10/100 |
| 5m | 1-3 | 1.0/1.0/2.0 | 0.87 | 9/117/741 | 327.0 | 8/60 |
| 5m | 3-5 | 1.0/1.0/2.0 | 0.86 | 8/103/552 | 363.8 | 6/46 |
| 15m | 0-1 | 0.3/1.0/2.0 | 0.85 | 8/44/276 | 109.6 | 6/50 |
| 15m | 1-3 | 0.2/1.0/1.0 | 0.96 | 10/98/441 | 96.8 | 12/85 |
| 15m | 3-5 | 0.2/1.0/1.0 | 0.96 | 13/121/499 | 64.2 | 12/88 |
| 15m | 5-10 | 1.0/1.0/1.0 | 0.96 | 20/131/502 | 38.4 | 13/77 |
| 15m | 10-15 | 1.0/1.0/1.0 | 0.96 | 19/114/469 | 38.3 | 12/72 |

### Speed of the book (ms; p10/p50/p90; share resolved within the window)

| measure | BTC 5m | BTC 15m |
|---|---|---|
| new best level: lifetime | 11/153/1459 (100% happen; n 373,692) | 17/195/2633 (100% happen; n 222,556) |
| best bid 1 tick past a newly joined level | 15/332/9046 (94% happen; n 373,692) | 42/1044/33202 (86% happen; n 222,556) |
| best bid 2 ticks past | 59/1128/18432 (91% happen; n 373,692) | 157/3471/59700 (78% happen; n 222,556) |
| own imbalance >= 0.6 -> < 0 | 14/173/1177 (100% happen; n 556,497) | 12/175/1900 (100% happen; n 419,106) |

### Load and receive delay

| | BTC 5m | BTC 15m |
|---|---|---|
| book rows/s (seconds with rows) p50/p99/max | 57/309/647 | 46/264/587 |
| receive delay l - x ms, all p50/p90/p99 | 9.8/22.0/165.8 | 10.0/25.2/169.5 |
| receive delay in the busiest 1% seconds p50/p90/p99 | 9.8/25.2/189.7 | 10.0/32.2/219.4 |

### Pull signals for a resting BTC 15m UP bid (per window minute; survival = no signal for the hold time, from random times)

| signal | THR | alts | raw triggers/min | episodes/min (>1 s apart) | survive 15 s | 60 s | 180 s |
|---|---|---|---|---|---|---|---|
| alt15 | 0.5c | 1 | 1281 | 8.7 | 0.08 | 0.05 | 0.01 |
| alt15 | 0.5c | 2 | 1116 | 10.8 | 0.13 | 0.09 | 0.03 |
| alt15 | 0.5c | 3 | 848 | 9.7 | 0.19 | 0.14 | 0.06 |
| alt15 | 1.0c | 1 | 898 | 12.2 | 0.10 | 0.07 | 0.03 |
| alt15 | 1.0c | 2 | 737 | 10.5 | 0.17 | 0.12 | 0.06 |
| alt15 | 1.0c | 3 | 542 | 7.6 | 0.26 | 0.18 | 0.09 |
| alt5 | 0.5c | 1 | 2690 | 7.4 | 0.05 | 0.02 | 0.00 |
| alt5 | 0.5c | 2 | 2476 | 9.8 | 0.09 | 0.03 | 0.00 |
| alt5 | 0.5c | 3 | 2053 | 10.5 | 0.13 | 0.05 | 0.00 |
| alt5 | 1.0c | 1 | 2150 | 11.1 | 0.06 | 0.02 | 0.00 |
| alt5 | 1.0c | 2 | 1902 | 11.4 | 0.11 | 0.04 | 0.00 |
| alt5 | 1.0c | 3 | 1515 | 10.0 | 0.16 | 0.07 | 0.00 |
| btc5 | 0.5c | 1 | 1589 | 10.3 | 0.12 | 0.04 | 0.00 |
| btc5 | 1.0c | 1 | 1460 | 9.9 | 0.14 | 0.05 | 0.00 |

### Which book moves first (episode starts: mid move >= 0.5c in 500 ms after 1 s quiet; nearest same-direction start of the other book within +-1 s)

| A -> B | matched | share A first | lag B - A ms p25/p50/p75 | share lag > 190 ms |
|---|---|---|---|---|
| alt15 -> btc15 | 16,073 of 66,102 | 0.82 | 73/308/615 | 0.62 |
| alt5 -> btc15 | 12,911 of 55,724 | 0.82 | 82/325/637 | 0.63 |
| alt5 -> btc5 | 18,137 of 55,724 | 0.80 | 80/357/658 | 0.66 |
| btc15 -> alt15 | 15,907 of 58,857 | 0.18 | -617/-312/-78 | 0.12 |
| btc15 -> btc5 | 35,451 of 58,857 | 0.61 | -158/68/258 | 0.31 |
| btc5 -> alt5 | 17,949 of 77,153 | 0.20 | -660/-361/-85 | 0.14 |
| btc5 -> btc15 | 35,547 of 77,153 | 0.39 | -259/-68/159 | 0.23 |

**Fees (measured, not assumed):** in the census every BTC 15m taker fill paid exactly 0.07·p·(1−p) per share (fee/(size·p·(1−p)) p10 = p50 = p90 = 0.070; 49k taker rows), the same as 5m. Gamma for the current 15m market: `feeSchedule {rate 0.07, exponent 1, takerOnly, rebateRate 0.2}`, `makerRebatesFeeShareBps 10000`, tick 0.01 (the recorded book also shows 0.1¢ steps at times). The `fee_rate_bps` field in the recorded prints is always 0 and can't be used. **Maker rebate = 20% of the taker fee = 0.35¢/share at 50¢, 0.25¢ at 75¢.**

**Conclusion (Part 1).**
- **Resting is easier on 15m.** Its book is about 9× quieter than 5m's before the last 5 minutes (38 vs 330–360 prints/min), and the spread is ≤ 1¢ 96% of the time. Once we join a new level, the best bid takes a median 1.0 s to move one tick past us (5m: 0.33 s) and 3.5 s for two ticks (5m: 1.1 s). That is 3× more durable than 5m.
- **Reacting is no easier.**
  - A new best level still lasts only ~0.2 s, as on 5m.
  - Top-of-book imbalance ≥ 0.6 falls back below 0 within a median 175 ms. An imbalance seen at decision time is mostly gone when a 190 ms order lands.
  - Every alt-book pull signal fires 8–12 times a minute. A resting order survives 60 s without a signal only 2–18% of the time (best: 3 alt 15m books moving 1¢, 18%).
- **The alt books do lead BTC 15m:** median ~310 ms, alts first in 82% of matched moves, more than 190 ms ahead in 62%. But only about a quarter of alt moves are followed by a BTC 15m move within 1 s.
- **BTC 15m moves slightly before BTC 5m** (median 68 ms), so the 5m book isn't a useful lead for 15m.
- **Load and receive delay** are like 5m: p99 264 rows/s; receive delay p50 10 ms, p90 32 ms in the busiest seconds.
- **So: can an order that lands in 190 ms and cancels in 90 ms rest usefully here?** Yes, if it doesn't need to react. Passive resting at the best bid survives seconds instead of a third of a second. Any reactive pull fires before the order has done any work, and the alt lead is long enough for an alt-triggered entry but noisy.


## 3. Part 2 — 5m ideas carried to BTC 15m

### 2a. F3 join-maker (the live `bid` and `vol` arms), BTC 15m, dev 11-14..16, strict fills, pess

- **Entry:** a new best level forms (≥ 5 shares, ≥ 30 s left). Join it post-only with BUY 5, one live order per token.
- **`vol`:** only when own-side top-of-book imbalance ≥ 0.6 at the decision.
- **Hold:** 15 s / 60 s / 180 s, or until 30 s before the close.
- **Pull:**
  - none;
  - `alt15`: ≥ 3 ETH/SOL/XRP/DOGE 15m books move 1¢ against within 500 ms;
  - `btc5`: the concurrent BTC 5m book moves 1¢ against;
  - `out`: someone improves past us.
- **Cells:** 32 configs × 2 scenarios. Full table with day CIs and 5 s / 60 s markouts: `~/overnight-wt/out/p2_join.md`.

Selected rows (¢/share; settle CI = 90% market bootstrap; rebate ≈ 0.25¢/share for every row, shown separately, not included):

| config | fills/day live / dublin | mo 1 s live / dublin | mo 30 s live / dublin | settle live [CI] | settle dublin [CI] |
|---|---|---|---|---|---|
| `bid` 60 s, no pull (live arm) | 1,572 / 1,676 | −1.10 / −1.00 | −1.40 / −1.24 | −1.39 [−1.92, −0.87] | −1.07 [−1.50, …] |
| `vol` 60 s, no pull (live arm) | 694 / 724 | −1.28 / −1.27 | −1.47 / −1.40 | −1.72 [−2.72, −0.70] | −1.59 [−2.54, …] |
| `bid` 15 s, no pull | 4,002 / 4,367 | −1.11 / −1.05 | −1.21 / −1.15 | −1.44 [−1.77, −1.07] | −1.33 |
| `bid` 180 s, no pull | 630 / 678 | −1.11 / −1.04 | −1.73 / −1.66 | −2.41 [−3.06, −1.74] | −2.29 |
| `bid` to last 30 s, no pull | 148 / 163 | −1.02 / −0.90 | −1.93 / −1.75 | −2.05 [−3.69, −0.62] | −2.03 |
| `bid` 60 s, alt15 pull | 2,834 / 2,856 | −0.85 / −0.60 | −0.97 / −0.57 | −0.52 [−1.23, +0.23] | +0.00 [−0.70, …] |
| `bid` 180 s, `out` pull | 2,080 / 2,579 | −1.19 / −1.02 | −0.96 / −0.87 | +0.17 [−0.69, +1.01] | +0.32 [−0.51, …] |
| `vol` 60 s, btc5 pull | 462 / 489 | −1.16 / −0.96 | −0.80 / −0.41 | +0.67 [−1.19, +2.38] | +0.76 [−0.86, …] |

**Reading:**
- No config has a positive 1 s markout or a settle CI above 0, under `live` or `dublin`. 0/32 and 0/32 have CI low > 0; about 1.6 would be expected by chance in each.
- The median 1 s markout is −1.09¢ (`live`) vs −0.90¢ (`dublin`), four times the rebate.
- Speed barely matters: the loss is adverse selection that is structural, not latency.
- Resting longer makes it worse (30 s markout −1.2 → −1.9¢ from 15 s to last-30 s holds).
- The pulls (`alt15`, `out`) improve markouts by ~0.25¢ and remove most of the volume, but never reach zero.
- The `vol` filter doesn't help.

**Imbalance at entry vs at fill** (`live`, all join configs pooled): of fills whose entry imbalance was ≥ 0.6, the 1 s markout is −1.16¢. Bucketing the same fills by imbalance *at the fill*, the ≥ 0.6 bucket is the least bad (−0.82¢ at 1 s, −0.72¢ at 30 s).
- The two differ a lot: 25 k fills had ≥ 0.6 at entry, 85 k at the fill.
- Orders that rest tend to fill when their side has become the heavy side, i.e. when the opposite side has been eaten.
- Neither version is positive.

### 2b. Frozen F7i-A / F7i-B on BTC 15m (frozen rules unchanged; dev 11-14..16, strict fills)
- **Pull sources:**
  - `alt15`: the ETH/SOL/XRP/DOGE 15m books (F7i's own trigger on the same timeframe);
  - `b5a5`: the concurrent BTC 5m book plus the four alt 5m books inside the window.
- **Fewer orders than on 5m:** improve mode needs a ≥ 2-tick spread, which 15m has only ~4% of the time.
- Markouts are counted only where > 30 s remain.

| pick | pull source | scenario | orders/day | fills/day | mo 1 s | 5 s | 30 s | settle ¢/sh | CI market | CI day | rebate ¢ |
|---|---|---|---|---|---|---|---|---|---|---|---|
| F7i-B | alt15 | live | 8,363 | 518 | -0.48 | -0.34 | -0.35 | +1.22 | [-0.63, +3.10] | [-0.02, +2.79] | 0.28 |
| F7i-A | alt15 | live | 1,449 | 66 | -0.23 | -1.84 | -0.18 | +0.77 | [-4.89, +6.34] | [-2.27, +4.20] | 0.29 |
| F7i-B | alt15 | dublin | 9,277 | 1,571 | +0.18 | +0.24 | +0.11 | +0.43 | [-0.65, +1.53] | [-0.41, +1.50] | 0.29 |
| F7i-A | alt15 | dublin | 1,601 | 163 | +1.14 | +1.26 | -0.37 | +3.59 | [-0.12, +7.09] | [+0.35, +6.10] | 0.29 |
| F7i-B | b5a5 | live | 8,328 | 512 | -0.62 | -0.39 | -0.21 | +1.19 | [-0.67, +3.14] | [-0.08, +2.85] | 0.28 |
| F7i-A | b5a5 | live | 1,449 | 64 | -0.18 | -1.62 | -0.27 | +0.11 | [-5.51, +5.71] | [-2.84, +3.38] | 0.29 |
| F7i-B | b5a5 | dublin | 9,337 | 1,433 | +0.12 | +0.15 | -0.03 | +0.15 | [-0.97, +1.37] | [-0.75, +1.23] | 0.29 |
| F7i-A | b5a5 | dublin | 1,609 | 160 | +1.07 | +0.87 | -0.09 | +2.68 | [-0.97, +6.30] | [-1.11, +6.09] | 0.29 |

**Reading:**
- At `dublin` speed the F7i mechanism shows up on 15m as on 5m, a third of the size: F7i-A 1 s markout +1.1¢, B +0.1–0.2¢.
- At `live` speed every markout turns negative (B −0.5 to −0.6¢, A −0.2¢). The edge is a speed edge, and we don't have the speed.
- No settle CI is above 0 by market. F7i-A `dublin` alt15 has a day-CI low of +0.35 on 3 days, which is too few days to mean anything.
- The `b5a5` source is no better than `alt15`, which matches Part 1: BTC 15m doesn't lag BTC 5m.
- Rebate ≈ 0.29¢/share.
- **Closed at `live` speed.**

### 2c. Favourite/longshot and "don't" zones as a maker on 15m
Join-maker `bid` 60 s, no pull, BTC 15m, by the price of the token we bought (¢/share; 90% market CI):

| token price | fills (3 d) | settle live [CI] | settle dublin | 1 s markout live | rebate |
|---|---|---|---|---|---|
| < 20¢ | 869 | −1.64 [−4.49, +1.49] | −2.12 | −0.62 | 0.12 |
| 20–40¢ | 959 | −3.87 [−7.77, +0.08] | −3.56 | −1.08 | 0.29 |
| 40–60¢ | 1,303 | **−2.23 [−3.54, −0.98]** | −1.51 | −1.40 | 0.35 |
| 60–80¢ | 858 | +0.57 [−3.78, +4.67] | +1.01 | −1.39 | 0.30 |
| 80–90¢ | 380 | +0.92 [−3.32, +5.13] | +1.65 | −1.12 | 0.18 |
| ≥ 90¢ | 347 | +1.87 [−0.51, +3.94] | +2.06 | −0.45 | 0.07 |

- The census pattern (longshot buyers lose, favourite buyers at ≥ 80¢ earn) shows up in the sign of settle, but no band's CI excludes 0 except 40–60¢, which is negative. Every band's 1 s markout is negative.
- **By minutes left at the fill (live):**

  | minutes left | 0–1 | 1–3 | 3–5 | 5–10 | 10–15 |
  |---|---:|---:|---:|---:|---:|
  | settle ¢/share | −6.2 | −1.5 | −0.9 | −1.0 | −1.9 |

  The last minute is the clear "don't" zone (CI [−12.9, −0.4]); nothing is a "do" zone.

## 4. Part 3 — ideas for a longer window

### 3a. Sibling books (15m vs the concurrent 5m in the last 5 minutes)
- **Mechanism:** both settle on the same 60 s Chainlink TWAP at the same instant. Strikes are the TWAP at each window's start, read from `~/feeds-rec` (the rule confirmed 83/83 on 11-15).
- **The test:** the market with the lower strike can't have the lower UP price. A violation = the other market's UP bid > this market's UP ask, so buying both ends pays ≥ $1 in every outcome.
- **Coverage:** 1-s samples, 11-15 and 11-16. 37 of 192 windows were skipped for TWAP gaps at a strike second.

| day | windows checked | samples | samples with a violation | of those, > both taker fees | windows involved |
|---|---:|---:|---:|---:|---:|
| 11-15 | 68 | 13,661 | 28 (0.20%) | 10 | 9 |
| 11-16 | 87 | 14,963 | 15 (0.10%) | 3 | 3 |

- **Size:** apart from one sample, violations net of fees are 0.2–3.8¢ for 1–3 s. The exception is 11-15 E=1794771000: 14¢ for one second, with strikes $19 apart.
- **Why it's unusable:** strikes this close need the exact TWAP value at the start second. A 1-s difference in the strike reading flips the sign. A riskless trade would need certainty about the strike, which our recording (≤ 2 s tolerance, with gaps) can't give.
- **Closed:** rare (≈ 0.15% of seconds), tiny, and it depends on strike precision.
- **As a lead signal:** Part 1 shows BTC 15m moves before BTC 5m (median 68 ms), so the 5m book isn't a lead for the 15m maker. That use is covered by F7i `b5a5` (2b) and is no better than alt15.

### 3c–g. Maker ideas for a slower book (BTC 15m, dev 11-14..16, strict fills, pess; full rows in `~/overnight-wt/out/p3_grid.md`)

| family | idea | configs | median mo 1 s live / dublin | median mo 30 s live | median settle live | best settle CI low | CI low > 0 |
|---|---|---:|---|---:|---:|---:|---:|
| c `hedge` | join at a new level (60 s), then rest the other side at pair cost ≤ 0.99/0.97/0.95 until 30 s before the close | 3 | −1.22 / −1.15 | −1.43 | −1.63 | −1.65 | 0 |
| d `pair` | patient pair: in a calm moment (1 s / 3 s) bid both best bids, no cancel, one pair at a time | 2 | −1.47 / −1.48 | −2.00 | −1.80 | −2.17 | 0 |
| e `calm` | calm-moment join (stable 1 s / 3 s, lands in 55 ms), imbalance filter any / > 0.6, offset 0 / −1 tick, TTL 15 / 60 s, re-check every 2 s | 16 | −1.27 / −1.27 | −1.39 | −1.66 | −1.87 | 0 |
| f `pre` | pre-open queue, both tokens at 50 / 49 / 48¢, alt cancel or none | 5 (+1 with no orders) | −1.50 / −1.50 | −2.58 | +0.43 (n 77–125/day, CI ±3–5¢) | – | 0* |
| g `mr` | mid momentum / reversion over 30 / 60 / 120 s (≥ 2¢ / 5¢), maker at the best bid, rest 60 s | 12 | −1.28 / −1.28 | −1.46 | −1.54 | −1.85 | 0 |

\* The one "CI above 0" pre-open cell is `pre|4800|alt` with a single fill in 3 days.
- **Pre-open:** the 15m book is visible 45 s before the window opens; the recorder starts there, so earlier opening can't be seen.
  - Orders at 48–50¢ fill 46–75% of the time, at −0.5 to +0.4¢ settle (CIs ±3–5¢), with −2.6¢ at 30 s.
  - The front-queue place does not "fill well later": it fills when price moves through 50¢.

**3c resting hedge (live), by minutes left at the first fill:**

| cap | completion (all) | < 3 min | 3–5 | 5–10 | 10–15 | completed pair P&L | one-leg settle |
|---|---|---|---|---|---|---|---|
| 0.99 | 84% | 67% | 75% | 85% | 91% | +1.0¢ | −22.3¢ |
| 0.97 | 77% | 58% | 65% | 77% | 86% | +3.0¢ | −23.1¢ |
| 0.95 | 72% | 52% | 59% | 72% | 82% | +5.0¢ | −22.9¢ |

- Fifteen minutes does give more reversals: completion reaches 82–91% with 10–15 minutes left, against 52–67% under 3 minutes.
- It doesn't fix what killed the 5m pair maker. The uncompleted leg is the one the market ran away from, and it loses 22–23¢/share.
- At cap 0.97: 0.77 × 3.0 − 0.23 × 23.1 ≈ −3.0¢ per entry.

**3d patient pair maker (live):**

| | stable 1 s | stable 3 s |
|---|---|---|
| pairs with both legs filled | 80% | 84% |
| both-leg settle | +0.5¢/share (+$16/day) | +0.5¢/share (+$19/day) |
| one-leg settle | −17.9¢/share (−$72/day) | −28.0¢/share (−$105/day) |

One-leg losses swamp the pair gains.

**Speed:** every family's markouts are identical under `live` and `dublin`. Unlike F7i, nothing here is speed-limited; the adverse selection is in the idea.


### 3b. Alt-triggered entry on BTC 15m
- **Rule** (F9 item 2 with the 15m target): when ≥ 1 / 2 ETH/SOL/XRP/DOGE 5m UP mids move ≥ 0.5¢ / 1¢ within 500 ms, post-only BUY 5 on BTC 15m on the favoured side.
  - Price: one tick inside a ≥ 2-tick spread, else at the best bid.
  - Pulls: an alt move the other way, someone improving past us, TTL 5 / 30 s.
  - Skip if BTC 15m already moved that way in the last 300 ms.
- Dev 11-14..16, strict fills, pess. 16 configs × 2 scenarios. Full table: `~/overnight-wt/out/p3b_table.csv`.

| config (thr, alts, TTL, skip) | fills/day live / dublin | mo 1 s live / dublin | mo 5 s live / dublin | settle live [CI] | settle dublin [CI low] |
|---|---|---|---|---|---|
| 1¢, 2 alts, 5 s, no skip (best live) | 3,633 / 4,963 | −0.73 / −0.26 | −0.78 / −0.23 | −0.65 [−1.36, +0.06] | −0.31 [−0.92] |
| 1¢, 1 alt, 5 s, no skip | 5,609 / 7,024 | −0.83 / −0.42 | −0.87 / −0.40 | −0.52 [−1.12, +0.09] | −0.58 [−1.05] |
| 0.5¢, 1 alt, 5 s, skip | 5,446 / 4,956 | −0.97 / −0.72 | −1.02 / −0.71 | −0.96 [−1.55, −0.36] | −1.03 [−1.60] |

- Medians over 16 configs: 1 s markout −0.85¢ `live`, −0.50¢ `dublin`. No settle CI above 0 in either scenario (0/32).
- Speed helps (the order lands closer to the BTC 15m move) but doesn't get there.
- The alt lead (~310 ms) is long enough in time, but only ~25% of alt moves carry through to BTC 15m (Part 1), so most entries are on noise.
- **Closed.**


### 2d. Taker ideas on BTC 15m: do fees still kill them? (dev 11-14..16, dsim taker fills, 0.07·p·(1−p) on every leg)

| rule | scenario | attempts/day | fill rate | fills/day | fee ¢/sh | exit 5 s ¢/sh | settle ¢/sh [90% CI market] |
|---|---|---|---|---|---|---|---|
| F1 | live | 1,041 | 0.96 | 995 | 1.15 | -3.22 | -0.77 [-2.25, +0.75] |
| F5 | live | 2,055 | 0.90 | 1,852 | 1.21 | -2.91 | -1.38 [-2.35, -0.42] |
| F6 | live | 22 | 0.84 | 19 | 0.80 | -2.12 | -9.56 [-17.79, -1.38] |
| LB-60 | live | 0 | 1.00 | 0 | 1.59 | +5.86 | +33.21 [+nan, +nan] |
| LB-70 | live | 2 | 0.80 | 1 | 1.53 | +12.80 | -18.93 [-65.36, +28.10] |
| LB-80 | live | 3 | 0.88 | 2 | 1.24 | -5.60 | -19.66 [-50.46, +9.60] |
| F1 | dublin | 1,041 | 0.98 | 1,019 | 1.16 | -3.16 | -0.84 [-2.32, +0.61] |
| F5 | dublin | 2,055 | 0.97 | 1,983 | 1.23 | -2.72 | -1.29 [-2.25, -0.33] |
| F6 | dublin | 22 | 0.96 | 21 | 0.83 | -1.50 | -7.54 [-15.61, +0.00] |
| LB-60 | dublin | 0 | 1.00 | 0 | 1.57 | +4.36 | +32.43 [+nan, +nan] |
| LB-70 | dublin | 2 | 0.80 | 1 | 1.38 | +2.80 | -48.63 [-76.77, -20.49] |
| LB-80 | dublin | 3 | 1.00 | 3 | 1.08 | -6.07 | -19.54 [-44.90, +5.82] |

- **F1** = follow a ≥ $50 print; **F5** = top-of-book |imbalance| ≥ 0.8 with a ≤ 1¢ spread; **F6** = buy the favourite at 60 s left; **LB-X** = late breakout (ask first reaches X in the last 60 s).
- **Yes, fees kill them.** Taker exits after 5 s lose 2.7–3.2¢ (the fee alone is ~1.2¢ a side), and settle is ≤ 0 for F1/F5/F6.
- Late breakout almost never triggers on 15m (≤ 3 per day), so it can't be judged.
- `live` and `dublin` differ by ≤ 0.2¢ on F1/F5.
- **Closed.**

### 3i. Who is profitable on BTC 15m? (RTDS census on this box covers 15m; dev 11-14 21:41 → 11-16)
- **Data:** 482,776 BTC 15m fill-participant rows in 204 settled markets. Wallet × role (maker = no fee, taker = fee > 0) pairs with ≥ $2,000 and ≥ 30 markets: 280 (144 maker, 136 taker).
- **Positive settled CI lower bound:** 16 makers and 16 takers, against ~14 expected by chance at one-sided 5%. **The population looks like noise around zero.**
- A first pass showed 104 "profitable makers": a bug in my script (the census writes fee = −1 for maker rows and I subtracted it). Fixed; `act_rec.py pnl` itself was right.
- **The steadiest large makers:**
  - `e29042f5d9…`: buy-only, 203 markets, $54.7k, **+2.97¢/$ [+0.97, +4.82]**.
  - `239e726f1f…`: buy-only, 202 markets, $19.6k, +3.07¢/$ [+0.85, +5.15].
  - Both are present in essentially every window, the profile of the live `bid`/`vol` model wallet.
- **The top two by CI** (`9f81dc…`, 31 markets; `32c248dc…`, 59 markets) are small samples:
  - `32c248…` earns in 20–100¢ tokens with 5–10 minutes left (+12.6¢/share) and loses in the last 3 minutes (−11 to −15¢);
  - `9f81dc…` buys 80–100¢ favourites at 3–10 minutes left (+3.4¢/share).
- `fills --summary` wasn't run: its breakdown is by Binance move, not allowed on data from 11-15 on. The band / minutes-left breakdown above replaces it.
- The model wallet 0x13c621 wasn't checked separately on 15m.
- **Reading:** the profitable 15m makers earn ~3¢/$ while posting in nearly every window. Our simulated versions of that behaviour (join / calm / imbalance) lose 1.3–1.9¢/share. They do something our phantom-order sim can't reproduce (queue position from always being there, or different entry prices), and a 3-day census can't say which.

## 5. Holdout — 2026-11-17 (frozen `frozen/F15.json`, committed 7cda9c7 before any 11-17 15m read; run once at 03:52 UTC)

These were checks, not candidates: no dev row qualified. Pass rule: settle market-CI low > 0 **and** 1 s markout > 0 under `live`.

| check | scenario | orders | fills | mo 1 s | mo 5 s | mo 30 s | settle ¢/sh [90% CI market] | rebate ¢ | pass |
|---|---|---|---|---|---|---|---|---|---|
| F15-1 F7i-B alt15 | live | 7,830 | 450 | -0.59 | -0.33 | -0.05 | -1.76 [-5.02, +1.44] | 0.29 | fail |
| F15-2 join 180 s + out | live | 7,931 | 2,152 | -1.22 | -1.36 | -1.43 | -0.12 [-1.39, +1.14] | 0.24 | fail |
| F15-1 F7i-B alt15 | dublin | 8,729 | 1,530 | +0.26 | +0.45 | +0.45 | +0.94 [-1.07, +2.89] | 0.29 | fail |
| F15-2 join 180 s + out | dublin | 8,190 | 2,603 | -1.13 | -1.24 | -1.09 | -0.42 [-1.83, +1.00] | 0.24 | fail |

- Both fail.
- F15-1 repeats the dev picture: positive 1 s markout only at `dublin` speed (+0.26¢), negative at `live` (−0.59¢).
- F15-2 has the join-maker's −1.2¢ markout.
- One holdout day (96 windows) can't resolve settlement differences of ~1¢ either way.

## 6. Candidates
**None.**
- Nothing on BTC 15m had a positive 1 s markout at `live` speed on dev, and nothing passed the holdout.
- Under the brief's bar, breakeven before the ~0.25–0.35¢ rebate, the best `live` rows lose ~0.5–0.9¢ at 1 s.
- No frozen rule, shadow criteria or live-probe spec is proposed.
- If one 15m idea were worth more data, it is F7i-A at Dublin-median speed (+1.1¢ 1 s markout on dev). That needs post ≤ ~30 ms, which the live box doesn't reach (190 ms when the book moves).

## 7. What could not be tested, and what would be needed
- **Our own orders in the book.** The calibration against live F7i shows the sim lets ~13% of orders land alone at a new price. Live, 270/276 had someone at our price first.
  - All maker numbers here are upper bounds.
  - Only live 5-share orders, or recording our own order IDs against the book, can measure queue position and reactions.
- **Book open before the recorder:** the recorder opens 15m books 45 s before the window, so whether the 15m book is open earlier (and who sits at the front) is unknown. Needed: subscribe at market creation (Gamma `startDate`).
- **Depth:** updown-rec has only the UP top of book. The pess queue for a level that becomes best later is unknown until it is top. feeds-rec has 5 levels for BTC 5m/15m only.
- **TWAP strikes to the second:** the sibling no-arb check needs the exact TWAP value at each start second. feeds-rec's RTDS feed had gaps (37 of 192 windows unusable) and gives values to the second only within ±2 s.
- **Holdout size:** one day (11-17, ~96 BTC 15m windows). Even a real 1¢ edge couldn't be told from zero on settlement in one day; markouts are the powered measure.
- **Alchemy-key items:** none were needed.
- **ETH/SOL/XRP/DOGE 15m as targets (3h):** not run, because nothing worked on BTC.
- **Placebo pulls:** not rerun on 15m, because no reactive pull survived at live speed; the 5m placebo result stands.

## 8. Closed, one line each
- **Join-maker on 15m (`bid`, `vol`, all holds, all pulls):** 1 s markout −0.85 to −1.4¢ at any speed; adverse selection, not latency.
- **F7i-A/B on 15m:** works only at `dublin` speed (A +1.1¢ at 1 s); negative at `live`; holdout F15-1 fails.
- **Alt-triggered BTC 15m entry:** −0.85¢ at 1 s (`live`), −0.50¢ (`dublin`); only ~25% of alt moves reach BTC 15m.
- **BTC 5m book as a lead for BTC 15m:** BTC 15m moves first (median 68 ms).
- **Sibling 15m/5m no-arb:** 0.1–0.2% of seconds, < 4¢, needs strike precision we don't have.
- **Resting hedge:** pairs complete 72–91% (better with more time left), but one-leg positions lose ~23¢/share.
- **Patient pair maker:** 80–84% of pairs complete at +0.5¢; one-leg pairs lose 18–28¢ and swamp the gains.
- **Calm-moment quoting (1 s / 3 s):** −1.2¢ at 1 s.
- **Pre-open queue at 48–50¢:** fills when price runs through 50¢, −2.6¢ at 30 s.
- **Mid momentum / reversion maker:** −1.2 to −1.4¢ at 1 s either way.
- **Favourite/longshot as maker:** right sign by band (≥ 60¢ +0.6 to +2¢ settle) but negative markouts and no CI above 0.
- **Taker ideas (F1, F5, F6, late breakout):** dead after fees; late breakout almost never triggers on 15m.

## 9. Count of cells looked at, and what chance alone would produce
- **Part 2:**
  - 64 join cells;
  - 8 F7i rows (2 picks × 2 pull sources × 2 scenarios);
  - 22 price-band / minutes-left cells;
  - 12 taker cells.
- **Part 3:**
  - 76 grid cells (38 × 2);
  - 32 alt-entry cells;
  - 2 sibling days;
  - 280 census wallet-role screens.
- **Total:** ≈ 216 strategy cells + 280 wallet screens on dev, and 2 frozen checks × 2 scenarios on the holdout.
- **Chance:** at one-sided 5%, ~11 strategy cells would show a settle CI above 0 by chance. **Observed: 0** (one pre-open cell with a single fill aside). Every family is below zero, not scattered around it.
- Census: 32 of 280 screens positive vs ~14 expected (noise level, see 3i).

## Also tonight (before the 15m study)
`~/reports/2026-11-18-live-scenario.md`: F7i-B calibration under `live` and 59 new BTC 5m maker configs (items 2–8). None survived; the frozen calm-join picks lost on 11-16.
879fc1d 2026-11-18 03:54:33 +0000 15m study: census fee-sentinel fix, holdout runner, result tables and reports
7cda9c7 2026-11-17 23:43:48 +0000 15m: freeze holdout checks F15-1 (F7i-B alt15) and F15-2 (join 180 s + out) before opening 2026-11-17; taker check script
f38d3b4 2026-11-17 22:35:17 +0000 15m study: part 2 join-maker + F7i-15m runners, part 3 grid (hedge/pair/calm/pre/mr), sibling check, census, report script
5c9acba 2026-11-17 22:25:04 +0000 15m study part 1: book anatomy, level/imbalance lifetimes, pull-signal survival, lead-lag, load, fees
d9f6cfa 2026-11-17 22:11:11 +0000 F9: live scenario (book +9, post 55/190, cancel 90, ack), F7i-B calibration, items 2-8 grid on dev, frozen picks before the 11-16 run
total 56
drwxrwxr-x  2 ubuntu ubuntu 4096 Nov 17 23:43 .
drwxrwxr-x 21 ubuntu ubuntu 4096 Nov 18 03:54 ..
-rw-rw-r--  1 ubuntu ubuntu  394 Nov 16 20:17 F1.json
-rw-rw-r--  1 ubuntu ubuntu 1385 Nov 17 23:43 F15.json
-rw-rw-r--  1 ubuntu ubuntu  408 Nov 16 20:31 F3_pre.json
-rw-rw-r--  1 ubuntu ubuntu 1455 Nov 16 20:41 F3i.json
-rw-rw-r--  1 ubuntu ubuntu  468 Nov 16 20:30 F4.json
-rw-rw-r--  1 ubuntu ubuntu  175 Nov 16 20:30 F5.json
-rw-rw-r--  1 ubuntu ubuntu  567 Nov 16 20:31 F6.json
-rw-rw-r--  1 ubuntu ubuntu 1118 Nov 16 20:51 F7i.json
-rw-rw-r--  1 ubuntu ubuntu  475 Nov 17 17:24 F8.json
-rw-rw-r--  1 ubuntu ubuntu  725 Nov 17 15:26 F8_rule.json
-rw-rw-r--  1 ubuntu ubuntu 1113 Nov 17 22:11 F9.json
-rw-rw-r--  1 ubuntu ubuntu  942 Nov 17 19:26 F9_rule.json
ubuntu@ip-172-31-25-97:~/overnight-wt$ 