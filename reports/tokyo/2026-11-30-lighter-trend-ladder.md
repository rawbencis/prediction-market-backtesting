# Tokyo 2026-11-30: trend ladder on Lighter binaries (TL1, TL1H)

Branch `research/lighter-trend-ladder` (from `research/lp-arb` @df440e0), worktree `~/trend-ladder`.
Code `tl1/`, frozen files `frozen/TL1_plan.json` (7043a0f, before any dev run), `frozen/TL1_pick.json`,
`frozen/TL1H_plan.json` (579a15f, before any 1h record). Paper research only: no orders, keys or accounts.

## Verdict

- **15m (TL1): CLOSED by the frozen stop rule.** None of the 1,020 cells with ≥ 150 dev fills nets ≥ +1.0¢/share (taker, D = 300 ms, E1). The best 90% lower bound in the grid is −7.6¢. Holdout A (11-21..27) was not opened for TL1. The deciding fact sits under the ladder: **Lighter's 15m favourites are overpriced at the ask, not underpriced.** Sampled every 10 s on dev, a tight book (spread ≤ 2¢) nets −1.3 to −5.4¢/share at every ask band from 50¢ to 95¢, and none is positive.
- **1h (TL1H): no evidence yet; recording started.** The series is live, but the market is almost empty. In 30 minutes the 1h books were two-sided 99.5% of the time at a 2–3¢ median spread, but about 10 shares deep, with 10 trades ($22) across both assets. Over its 32-day history it has averaged about $11k/day against $99k/day for 15m. Public history (to 11-27) has 942 favourite taker buys with ≥ 5 min left, netting −2.0¢ [−10.8, +7.1]; the positive taker P&L is confined to the last 5 minutes, which TL1H never picks. Recorder running since 2026-11-29 23:01 UTC; frozen plan: dev 11-30..12-20, holdout 12-21..01-10. **The disk reaches the recorder's 20 GB floor in about 3.2 days (≈ 12-03)**, long before the dev window ends, unless the operator frees space (see Disk).

## What was built

| file | what |
|---|---|
| `tl1/sim.py` | per-window simulator: trigger, IOC at D ms against the recorded top 3, pessimistic re-check at +100 ms, E1/E2, maker entry (descriptive), mids at +5/30/120 s |
| `tl1/records.py` | one UTC day → `tl1/out/records/DAY.parquet`, one hour file at a time; refuses ≥ 11-28 (15m) and 1h holdout days before `TL1H_pick.json` |
| `tl1/validate.py` | V1/V2 synthetic (same simulator), V3 outcomes vs Chainlink and crossed-book check |
| `tl1/analyze.py` | bias table (Binance 1m, inputs end at window open), 4,860-cell grid, window-clustered bootstrap (BTC+ETH of a window together, B = 2000), calibration, bias−mirror, ladders, variants, maker, stop/pick; `hold` mode for a frozen pick |
| `tl1/calib_curve.py` | post-hoc diagnostic: ask vs win every 10 s (dev only) |
| `tl1/binance.py` | public 1m klines, 1 req/s |
| `tl1/history.py`, `tl1/history_table.py` | Part B.3 public trade history + descriptive table |
| `tl1/lighter_rec_1h.py`, `deploy/lighter-1h-rec.service` | 1h recorder copy + unit |
| `tl1/snapshot.py` | Part B.2 summary |

## Validation (before any dev P&L was read)

**Live probe timing (for D).** `~/lp-arb/probe/2026-11-2{6,7}.jsonl`, live Lighter IOCs: send → exchange `transaction_time` p10/p50/p90 = **153 / 161 / 167 ms** (n = 109 fills, max 193). 130 of 152 non-rejected IOCs filled (85.5%). The probe supports **D = 160**; D = 300 stayed primary because the brief registers it. D = 160 is reported beside it and changes nothing (below).

**V1, synthetic calibrated binary** (3,000 windows, Brownian underlying, mid = true probability, 2¢ spread, 250 ms rows, run through `simulate_window`). At the true probability at match time, every level nets exactly −(half-spread + fee): diff ≤ 0.004¢ at all six levels (e.g. L55 −1.247 vs −1.247; L80 −1.151 vs −1.155). Realised-outcome nets (−1.6 to −2.6¢, 90% CIs ±1.3¢) contain the target except L75's barely. Bias − mirror at the true probability: 0.000¢ for S1 and R. On realised outcomes S1 is +2.2¢ [−0.6, +5.0] and R −4.0¢ [−7.2, −1.2]; that one exclusion out of four tests is chance at 3,000 windows, and a reminder of how noisy settlement P&L is.

**V2, planted +3 points:** at the true probability every level nets +3 − costs to within 0.003¢ (+1.75 … +1.85¢). Realised: +1.6 … +2.5¢, all six CIs above 0. Bias − mirror ≈ 0. A real 3-point underpricing would show up in this pipeline.

**V3, recorded data (dev):** outcomes agree with Chainlink end ≥ start on **1,825 / 1,825** windows (candle `ts` = window boundary; 12 windows lack a candle). With `ts = e − 1` it is 1,806/1,809, so the convention is `ts = e`. Up ask + Down ask + both fees ≥ $1 on all 7,689,515 valid book rows (min $1.0103): the book reconstruction is never crossed.

**V4:** simulated IOC fill rate at D = 300 is **97.4%** (D = 160: 98.4%), against the probe's 85.5%. The probe fired at arb moments, which are faster-moving than mid crossings, so the two are not the same trigger. If anything the simulation's fills are optimistic, which only strengthens a negative result. The pessimistic row (quote still ≥ 5 shares at +100 ms) keeps 99.3% of fills.

## Part A: 15m (dev 11-11..11-20)

Dev: 1,835 BTC/ETH windows with outcomes (11-11 is partial: the recorder started mid-day, 82 windows without outcome), 18,977 records with ≥ 2 min left, 18,490 taker fills at D = 300.

### Why the registered trigger buys wide books

At window open Lighter's book is very wide: e.g. BTC 37/57¢ and ETH 31/99¢ at +0.1 s on 11-15 10:00. "The first time the side's mid ≥ L" therefore fires in the first seconds at L55–65 (median 0.8 / 1.4 / 3.1 s into the window), with a median spread at the trigger of **51 / 51 / 47¢**. At L80 the median is still 25¢ (median 4 min in). A mid crossing tends to happen when one side of the book is pulled, so the IOC pays a wide, stale ask: at L55 the mean price paid is 70¢ for a side that wins 50%. The post-hoc spread gate leaves the gated cells nearly empty (2–73 triggers per level at ≤ 4¢). This is why I added the two post-hoc diagnostics below, labelled as such and never picked.

### Calibration table (pooled, bias ANY, spread any; taker D = 300, 5 sh, E1)

| level | time left | triggers | fill rate | mean price ¢ | fee ¢ | win | net ¢/sh | 90% CI |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 55 | [15,10) | 3630 | 0.92 | 70.3 | 0.17 | 0.50 | −20.6 | −21.4, −19.9 |
| 60 | [15,10) | 3558 | 0.98 | 71.3 | 0.16 | 0.51 | −20.8 | −21.5, −20.2 |
| 65 | [15,10) | 3335 | 0.99 | 70.8 | 0.17 | 0.52 | −18.5 | −19.2, −17.7 |
| 65 | [10,5) | 92 | 0.99 | 65.0 | 0.20 | 0.56 | −9.2 | −19.0, +0.6 |
| 70 | [15,10) | 2728 | 1.00 | 70.1 | 0.19 | 0.58 | −12.5 | −13.7, −11.3 |
| 70 | [10,5) | 287 | 0.98 | 70.0 | 0.19 | 0.59 | −11.6 | −17.2, −6.1 |
| 70 | [5,2) | 105 | 0.96 | 72.1 | 0.18 | 0.63 | −9.0 | −17.7, −0.4 |
| 75 | [15,10) | 2041 | 0.99 | 74.0 | 0.18 | 0.65 | −9.4 | −11.2, −7.5 |
| 75 | [10,5) | 506 | 0.99 | 75.6 | 0.17 | 0.62 | −13.4 | −17.5, −9.2 |
| 75 | [5,2) | 199 | 0.97 | 77.7 | 0.16 | 0.69 | −8.7 | −15.1, −3.1 |
| 80 | [15,10) | 1450 | 0.99 | 79.5 | 0.15 | 0.71 | −8.5 | −10.8, −6.3 |
| 80 | [10,5) | 674 | 0.97 | 80.6 | 0.15 | 0.74 | −6.9 | −10.1, −3.8 |
| 80 | [5,2) | 282 | 0.95 | 82.6 | 0.14 | 0.72 | −10.5 | −15.3, −5.7 |
| 80 | < 2 (never picked) | 131 | 0.92 | 87.0 | 0.10 | 0.74 | −12.7 | −19.2, −6.2 |

Rows with < 30 triggers are omitted (L55/L60 after the first 5 minutes: 2–32 triggers). Per asset: BTC −15.6 to −17.5¢ at L55–65 and −7.5¢ at L80; ETH worse at L55–60 (−24 to −25¢, an 87% fill rate at L55) and −9.1¢ at L80. All rows for all three scopes and spread gates are in `tl1/out/dev/calib.csv` (216 rows). With the spread gate ≤ 2¢ every level has 2–12 triggers in total.

### Bias vs mirror (pooled, all time ≥ 2 min, any spread)

63 tests (7 models × 9 level specs). **1 has a 90% CI excluding 0** (EMA at L80: −4.3¢ [−8.6, −0.04]), about what chance gives (≈ 6 expected at 10% two-sided). The models picked the eventual winner 48–50% of the time at L55 (`side_hit`), the same as LT1.

| model | L55 diff | L70 diff | L80 diff | L55-75 | L70-80 |
|---|---:|---:|---:|---:|---:|
| R | +0.1 | +1.5 | −0.8 | +0.5 | +0.6 |
| S1 | −2.7 | +0.4 | −3.4 | −1.4 | −1.8 |
| M15 | −2.3 | −0.5 | −4.0 | −1.7 | −2.5 |
| M60 | +0.4 | +1.3 | −1.0 | +0.8 | +0.4 |
| M240 | +0.0 | +0.7 | +0.2 | +0.4 | +0.3 |
| EMA | −4.0 | −2.9 | −4.3* | −3.1 | −3.6 |
| D24 | +0.2 | +2.6 | +1.2 | +1.4 | +2.1 |

¢/share, model − mirror; CIs ±4–5¢ (`tl1/out/dev/bias_mirror.csv`). The short-horizon momentum models (S1, M15, EMA) lean **negative**, i.e. their mirrors (fade the last move) did slightly better, but none survives the multiplicity.

### Ladder table (pooled, ANY, ≥ 2 min left, any spread)

| ladder | fills | fills/day | net ¢/sh | $/day 5 sh | $/day 30 sh | hit | mean loss on losing rungs ¢ | worst window $ | worst day $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 55 | 3367 | 337 | −20.6 | −346 | −2,087 | 0.50 | −70.7 | −4.95 | −460 (11-13) |
| 60 | 3518 | 352 | −20.8 | −365 | −2,209 | 0.51 | −71.5 | −4.95 | −489 (11-13) |
| 65 | 3436 | 344 | −18.2 | −312 | −1,885 | 0.53 | −70.9 | −4.95 | −434 (11-13) |
| 70 | 3097 | 310 | −12.3 | −190 | −1,155 | 0.58 | −70.5 | −4.95 | −271 (11-13) |
| 75 | 2718 | 272 | −10.1 | −137 | −824 | 0.65 | −74.7 | −4.95 | −190 (11-13) |
| 80 | 2354 | 235 | −8.3 | −98 | −591 | 0.72 | −79.5 | −4.95 | −144 (11-15) |
| {55..75} | 16136 | 1614 | −16.7 | −1,350 | −8,160 | 0.55 | −71.4 | −23.0 | −1,843 (11-13) |
| {60,70} | 6615 | 662 | −16.8 | −556 | −3,364 | 0.54 | −71.1 | −9.8 | −760 (11-13) |
| {70,75,80} | 8169 | 817 | −10.4 | −425 | −2,570 | 0.64 | −73.9 | −14.8 | −593 (11-13) |

$/day counts both assets and both sides (ANY buys whichever side triggers, so most windows buy both sides at L55–65).

**Variants, same records (pooled, ≥ 2 min):** E1 −15.7¢; **E2 stop −27.1¢** (the stop sells into the wide bid: ≈ −11¢ worse, as the martingale argument predicts plus the spread); D = 160 −16.2¢; limit + 1¢ −15.7¢; pessimistic fill −15.7¢; 30 shares −15.8¢. No execution choice changes the sign.

**Maker entry (descriptive, never picked).** Bid at side bid + 1¢ for 10 s, filled only by recorded taker sells through it: 3–10% of triggers fill; size-weighted markout vs Lighter mid at 5 s −3.2 … +0.2¢ and at 30 s −3.8 … +0.4¢ (negative at L60–80, both sizes), which is adverse selection again. ¢/share to settlement is −0.5 … +9.6¢, but on 103–237 fills, clustered and noisy (`tl1/out/dev/maker.csv`).

### Multiplicity, detectable edge, top cells

- Cells looked at: **4,860** (9 level specs × 4 time buckets × 3 spread gates × 15 biases × 3 scopes). 1,020 have ≥ 150 fills. **0** of them net ≥ +1¢, and the calibration null (−(half-spread + fee) per cell, with each cell's own SE) predicts 0.09 by chance. 0 cells have a lower bound > 0.
- Smallest detectable edge (2.5 SE): **4.6¢ for the median eligible cell, 0.84¢ for the largest** (pooled L55–75, ANY). The pooled ladders could have detected the 1–3¢ underpricing the brief hoped for, and they measure −10 to −17¢.
- Top 10 dev cells by lower bound (all negative): 80 [10,5) any ~R btc −2.0¢ [−7.6, +3.2] (171 fills); 80 [15,10) ~EMA btc −3.9 [−7.8, −0.1]; 80 [10,5) ~S1 btc −2.9 [−8.6, +2.6]; 80 [15,10) ~EMA pooled −5.3 [−8.6, −2.1]; 80 [10,5) ANY btc −4.7 [−8.6, −1.2]; 80 all ~EMA pooled −6.1 [−8.7, −3.8]; 80 [15,10) D24 btc −4.6 [−8.7, −0.6]; 80 all D24 btc −5.7 [−8.8, −2.6]; 80 [10,5) M240 btc −3.4 [−8.8, +1.6]; 80 all ~M15 pooled −6.3 [−8.8, −3.8]. The top cell's bias is the **random mirror**.

### Frozen pick

`frozen/TL1_pick.json`: **no pick.** The stop rule applies, so TL1 is closed and holdout A was not opened for TL1.

### Post-hoc diagnostics (dev only, never picked; written after the stop rule fired)

**D1, calibration at the ask.** Every 10 s of every dev window, each side's best ask; net = 1{side wins} − ask − fee; window-clustered CI. This answers the brief's central question without any trigger.

| ask band ¢ | spread ≤ 2¢: samples | win | net ¢/sh | 90% CI | spread ≤ 4¢: net | spread any: net |
|---|---:|---:|---:|---|---:|---:|
| 50–55 | 2829 | 0.51 | −1.3 | −2.5, −0.1 | −1.8 | −3.5 |
| 55–60 | 2959 | 0.55 | −2.1 | −4.5, +0.3 | −2.0 | −3.5 |
| 60–65 | 3101 | 0.57 | −5.4 | −8.1, −2.6 | −3.2 | −4.0 |
| 65–70 | 2576 | 0.64 | −3.0 | −5.9, +0.1 | −2.4 | −3.9 |
| 70–75 | 2022 | 0.68 | −4.5 | −7.7, −1.2 | −5.0 | −4.8 |
| 75–80 | 1695 | 0.73 | −4.2 | −7.8, −0.7 | −4.8 | −4.6 |
| 80–85 | 1552 | 0.81 | −1.4 | −4.8, +1.7 | −3.0 | −5.7 |
| 85–90 | 1361 | 0.85 | −1.7 | −5.0, +1.3 | −1.8 | −13.6 |
| 90–95 | 1396 | 0.90 | −2.0 | −5.0, +0.9 | −2.7 | −4.3 |

Time left [15, 2) min, BTC + ETH. On a ≤ 2¢ book the cost of crossing is ≈ 1.2¢, so these bands are worse than calibrated at the mid as well: favourites at 60–80¢ win 3–4 points less than their price. No time bucket or asset reverses it: of 27 band × time cells at ≤ 2¢, one is positive (65–70 with < 5 min left, +1.6¢ on 150 samples). By asset, BTC is negative in all nine bands and ETH in all nine (ETH 75–90 ≈ 0).

**D2, spread gate inside the trigger** (trigger = first row with side mid ≥ L **and** spread ≤ g; same grid, `tl1/out/diag_g{2,4}/`):

| trigger gate | cells ≥ 150 fills | net ≥ +1¢ | expected by chance | LB > 0 | ladders (pooled, ANY) |
|---|---:|---:|---:|---:|---|
| ≤ 4¢ | 2,334 | 67 | 264 | 0 | −3.0 … −3.8¢ |
| ≤ 2¢ | 3,243 | 231 | 612 | 18 | −1.0 … −2.6¢ |

The ≤ 2¢ tail (best: L70-80, [5,2), M60, ETH, +7.3¢ [+2.1, +11.8], 173 fills) is what a 4,860-cell search over a −1 to −2¢ population produces. Fewer cells clear +1¢ than calibration alone would give. 22 of the top 25 sit in the thinnest bucket ([5,2) min), and the random-side mirror ~R appears there as often as any model. I would not freeze a TL2 on this. If the operator wants one anyway, it needs a forward 15m holdout (see Deviations: Part B read 11-21..27).

## Part B: 1h

### B.1 Facts

| | 1h |
|---|---|
| live? | yes: `btc-updown-1h` and `eth-updown-1h` (events API), 3 windows listed per asset at a time, recurrence 3,600 s |
| series start | first 1h window 2026-10-27 17:00 UTC (first traded 18:00); 15m since 2026-10-19 14:00 |
| settlement | Chainlink, quoted from the market rules: "Up if the chainlink ETH price at the end of the 1h window is at least the one at its start" (BTC alike) |
| trading opens | 2 h before the window starts (`trade_start_ms` = epoch − 7,200 s), closes at window end; min size 5 |
| recorded before this brief? | **no**. The Lighter recorder (`~/lighter-data`) keeps 15m only. `tl1/lighter_rec_1h.py` has recorded 1h since 2026-11-29 23:01 UTC |

### B.2 Snapshot, 2026-11-29 23:01–23:31 UTC (same 30 minutes, `tl1/snapshot.py`)

| series | two-sided | median spread | time ≤ 2¢ | median size at best (bid / ask) | trades/min | $ traded |
|---|---:|---:|---:|---|---:|---:|
| 1h BTC | 99.8% | 2¢ | 65% | 10 / 10 | 0.27 | $17 |
| 1h ETH | 99.5% | 3¢ | 49% | 10 / 105 | 0.07 | $5 |
| 15m BTC | 64% | 3¢ | 25% | 10 / 10 | 0.73 | $105 |
| 15m ETH | 72% | 4¢ | 16% | 727 / 15 | 0.50 | $342 |

The 1h book is quoted tighter than 15m and almost always two-sided, but about 10 shares deep, and it barely trades. This is one half-window, so it is a snapshot, not a distribution.

### B.3 Trade history, settled markets up to 2026-11-27 (descriptive; selects nothing)

Sources: public `trades` API for every 1h market and the 15m markets before 11-12 (`tl1/history.py`, 5,998 markets, 1.2 s/request), plus the recorder's `lt` files for 15m 11-12..11-27. Outcomes come from the API's `market-settlement` rows (0 inconsistent) and the recorder's outcome file. Checks: API and recorder agree on 110/110 overlapping 15m outcomes. On 11-11 the recorder holds 3,265/3,265 of the API's trade IDs. 241 trades have no outcome and are dropped.

Volume: **1h** has 6,188 trades in 501 windows (of about 770) over 32 days, about $11k/day in Up-price notional. **15m** has 207,424 trades over 40 days, about $99k/day. The top 3 taker accounts hold **46%** of 1h taker shares and 26% of 15m.

"Favourite taker buy" means a taker bought the side priced ≥ 55¢. Net = payout − price − fee (0.01·p(1−p)) per share, size-weighted. CI = 90%, bootstrap by window. These are trades someone *chose* to make at their own price, not a rule anyone can replay. There are about 50 cells per table with no correction, so single cells are not evidence.

**Pooled, by the minutes a trigger could use:**

| | trades / windows | net ¢/share [90% CI] |
|---|---:|---|
| 1h, ≥ 5 min left (TL1H territory) | 942 / 243 | **−2.0 [−10.8, +7.1]** |
| 1h, < 5 min left (never picked) | 1,851 / 210 | +9.8 [+7.0, +12.5] |
| 1h, < 5 min, without top 3 | 897 / 187 | +7.6 [+2.6, +12.3] |
| 15m, [15, 2) min left | 71,957 / 3,739 | +0.7 [−1.6, +2.9] |
| 15m, < 2 min left | 11,850 / 1,684 | +2.8 [+0.7, +5.0] |
| 15m, < 2 min, without top 3 | 9,528 / 1,583 | +2.3 [−0.4, +4.9] |

The top 3 1h accounts trade **only** in the last 5 minutes: removing them changes no ≥ 5 min cell. In both series the favourite's taker edge sits in the final minutes, where prices already look like settled outcomes (80–90¢ bands win 87–97%). That looks like takers acting on the Chainlink/spot move faster than the book reprices. It is not a strength signal at window open. Over the minutes TL1H can trade, 1h history is flat with a wide CI, from 942 trades. It neither supports nor kills TL1H, and the recorder is the only way to learn more.

**1h, all takers**: net ¢/share [90% CI], (trades / windows)

| ask band | [60,40) | [40,20) | [20,5) | <5 |
|---|---:|---:|---:|---:|
| 55-60 | +19.9 [+3.4, +31.8] (144/52) | -14.1 [-53.0, +20.5] (62/26) | +24.6 [-29.3, +40.1] (28/21) | +23.6 [+8.0, +36.8] (77/34) |
| 60-65 | -14.9 [-33.1, +6.6] (121/49) | -3.6 [-39.8, +29.4] (67/35) | -33.8 [-53.3, +14.8] (28/23) | +1.7 [-23.3, +30.0] (101/37) |
| 65-70 | -29.7 [-49.9, +6.7] (61/36) | -18.4 [-43.8, +29.0] (22/19) | -28.6 [-51.9, +7.3] (18/13) | +8.0 [-7.7, +22.6] (101/40) |
| 70-75 | -31.6 [-53.8, +23.6] (44/28) | +2.3 [-35.2, +23.4] (31/20) | -8.4 [-38.5, +20.2] (19/14) | +22.4 [+17.4, +26.1] (101/46) |
| 75-80 | +11.2 [-13.3, +23.7] (17/14) | +14.8 [-12.7, +23.1] (55/16) | +18.7 [+9.0, +23.0] (18/12) | +20.1 [+15.3, +22.9] (155/48) |
| 80-90 | -14.4 [-65.7, +16.8] (16/14) | +12.0 [+2.9, +16.0] (43/25) | -4.8 [-46.8, +14.4] (64/21) | +11.8 [+8.7, +14.2] (454/93) |

Without the top 3, the [60,40), [40,20) and [20,5) columns are identical. The < 5 column becomes +24.7 [+6.6, +34.3], +25.3 [+5.8, +35.8], +1.3 [−19.7, +23.5], +20.7 [+10.1, +27.0], +14.3 [+0.2, +22.5], +3.0 [−10.5, +14.1] (bands 55→90).

**15m, all takers**: net ¢/share [90% CI], (trades / windows)

| ask band | [15,10) | [10,5) | [5,2) | <2 |
|---|---:|---:|---:|---:|
| 55-60 | +4.3 [-2.1, +10.3] (5842/2056) | +2.1 [-2.3, +6.4] (3856/1272) | -2.9 [-8.2, +2.7] (2388/837) | +7.6 [+1.1, +13.5] (1146/381) |
| 60-65 | -0.5 [-7.4, +6.3] (5592/2087) | +2.8 [-1.3, +6.7] (4342/1394) | -0.6 [-5.7, +4.4] (2670/930) | +6.0 [-0.4, +12.1] (1118/393) |
| 65-70 | +1.2 [-5.9, +7.9] (4594/1856) | +1.3 [-2.6, +4.9] (4438/1572) | +0.9 [-3.6, +5.2] (2597/1020) | +6.7 [+0.9, +12.2] (1130/426) |
| 70-75 | -4.9 [-14.3, +3.1] (3367/1437) | +7.6 [+1.5, +12.9] (4143/1559) | +0.1 [-4.5, +4.6] (2645/1016) | +9.8 [+3.4, +15.1] (1117/459) |
| 75-80 | -0.5 [-8.2, +6.2] (2359/1053) | +2.6 [-1.2, +5.8] (3738/1500) | -3.1 [-8.5, +2.1] (2449/1024) | +8.5 [+3.2, +12.7] (1278/487) |
| 80-90 | -2.9 [-11.9, +3.9] (2139/884) | -1.6 [-6.1, +2.7] (5030/1785) | +0.9 [-3.2, +4.5] (3710/1346) | +2.0 [-2.5, +6.0] (2462/747) |

**15m, without top-3 takers**: net ¢/share [90% CI], (trades / windows)

| ask band | [15,10) | [10,5) | [5,2) | <2 |
|---|---:|---:|---:|---:|
| 55-60 | +6.6 [-1.1, +13.7] (3997/1675) | +2.1 [-3.4, +7.7] (2943/1117) | -4.2 [-10.9, +2.4] (1821/730) | +6.1 [-2.2, +13.6] (922/324) |
| 60-65 | -1.3 [-10.0, +6.7] (3558/1588) | +3.2 [-2.1, +8.2] (3253/1202) | -2.2 [-8.7, +4.0] (2079/800) | +7.8 [+0.7, +14.3] (880/328) |
| 65-70 | +0.4 [-8.2, +8.9] (2808/1323) | +0.9 [-3.7, +5.5] (3233/1336) | +0.9 [-4.5, +5.9] (1972/903) | +4.8 [-2.7, +12.5] (893/359) |
| 70-75 | -5.7 [-16.8, +4.8] (2048/1004) | +10.2 [+2.7, +15.9] (2890/1266) | +1.2 [-4.2, +6.4] (1931/877) | +11.9 [+4.2, +17.6] (873/375) |
| 75-80 | -1.8 [-11.4, +5.8] (1509/745) | +4.4 [-0.3, +8.5] (2578/1161) | -5.9 [-12.8, +1.0] (1783/882) | +8.7 [+2.6, +13.5] (992/404) |
| 80-90 | -2.6 [-13.3, +5.3] (1383/612) | -3.1 [-9.6, +2.7] (3407/1370) | +1.8 [-3.2, +6.0] (2689/1139) | +0.7 [-4.8, +6.0] (1855/635) |

The 15m pre-window rows (231 trades, mostly 55–60¢) are in `tl1/out/history/favourite_taker_buys.csv`. 1h had no favourite taker buys before its window opened.

### B.4 Recorder

**Status (2026-11-30 01:09 UTC):** running in `tmux -L research`, session `tl1`, window `rec1h`, PID 899307. It is a restart loop (`~/lighter-data-1h/run_rec.sh`) around `python3 tl1/lighter_rec_1h.py rec --out ~/lighter-data-1h --discover-s 60`, from the `~/trend-ladder` worktree (file identical at 579a15f). It writes 8 markets, outcomes for the 23:00 and 00:00 windows (both Up), no errors, about 2 MB/h (3.6 MB in total), so about 50 MB/day. That is under 1% of the box's daily disk growth. The 23:00 11-29 window is partial (the recorder started at 23:01, two hours after that market opened). 11-30 is the first full day, as frozen. Smoke test: `records.py --tf 60` on 11-29 built 24 records for its 2 windows (counts only; no P&L read).

Guards: it exits with code 3 when free disk < 20 GB (`shutil.disk_usage().free`, same as `df` Avail) or RSS > 200 MB. The loop and the unit do not restart after exit 3. Book rows stop for the rest of a UTC day once that day passes 200 MB.

The tmux copy dies on reboot. **Operator install** (needs sudo, so not done here). Do the steps back to back so the gap stays under the 5-minute day rule:

```bash
git -C ~/pascal-lighter fetch origin research/lighter-trend-ladder
git -C ~/pascal-lighter worktree add --detach ~/tl1h-rec 579a15f      # pinned, reviewed recorder code
tmux -L research kill-window -t tl1:rec1h                              # stop the research copy
sudo cp ~/tl1h-rec/deploy/lighter-1h-rec.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now lighter-1h-rec
tail -3 ~/lighter-data-1h/rec.log                                      # expect "rows {...} last_err=None" within a minute
```

Rollback: `sudo systemctl disable --now lighter-1h-rec`. The data directory is unchanged, so the frozen TL1H commands work either way. A recorder exit or gap > 5 min costs that day under the frozen day rule and pushes the dev/holdout dates forward. Check `rec.log` for `guard exit`.

### B.5 Frozen plan

`frozen/TL1H_plan.json` (579a15f, frozen 2026-11-29 23:40 UTC, before any 1h record existed). Dev 2026-11-30..12-20, run after **2026-12-21 00:30 UTC**. Holdout 2026-12-21..2027-01-10, run after **2027-01-11 00:30 UTC** and only once `frozen/TL1H_pick.json` is pushed. Holdout B is 01-11..01-31 if the result is EXTEND. The exact commands are in the JSON (`commands.dev`, `commands.holdout`). The code guards refuse 1h days after 12-20 until the pick file exists.

## Disk

Measured with `df` (Avail, 1e9 bytes):

| when (UTC) | free |
|---|---:|
| 2026-11-27 23:28 (Pascal/Lighter report) | 61.7 GB (57.5 GiB) |
| 2026-11-29 23:07 | 44.9 GB |
| 2026-11-30 01:09 | 45.3 GB |

That is **−8.0 GB/day** over 49.7 h (the two-hour reading is noise: something else on the box freed space). The rest is projection:
- **20 GB floor:** about 3.2 days → **≈ 2026-12-03**. Both the 1h recorder and the 15m Lighter recorder's own guard stop there.
- **Disk full:** about 5.7 days → **≈ 12-05**.

The growth is not Lighter. The 15m recorder wrote 26 MB (11-28) and 42 MB (11-29), and the 1h recorder writes about 50 MB/day. It comes from other jobs on the box (the earlier report blamed the Pascal recorder, ≈ 12 GB/day). I did not touch them. **For TL1H to get its 21 + 21 full days, the operator must free space or move the high-volume recorders before ≈ 12-03.** Otherwise the 1h recorder exits with code 3, the day rule drops every day after that, and the frozen dates slide.

## Deviations from the brief

1. **"all [15,2)" time bucket** added to the grid beside the brief's three buckets (registered in `TL1_plan.json` before dev). 
2. **Post-hoc diagnostics D1 (calibration every 10 s) and D2 (spread gate inside the trigger)** were run after the stop rule fired, on dev only. They are labelled as diagnostics and never picked. The D2 code refuses 15m days ≥ 11-21.
3. **TL1H moves the spread gate inside the trigger** (three record sets), registered in `TL1H_plan.json` before any 1h record existed, because of what TL1 dev showed. The pick universe is 3,564 cells; PASS needs ≥ 15/21 positive days (TL1's 5/7 ratio).
4. **Part B.3 read 15m trades for 11-21..11-27** (holdout A days), as the brief's B.3 asks ("settled markets up to 2026-11-27"). TL1 was already closed, so nothing was decided on them. **Any future 15m test needs a forward holdout** (≥ 11-28 is PF1's; later days are clean). Nothing ≥ 11-28 was read for 15m, and nothing in `~/rd3-res`, `~/mom-res`, `~/breakout-res` or `rd45` was read.
5. **15m history for 11-12..27 comes from the recorder's `lt` files**, not the API, to save about 3,000 requests. The overlap check on 11-11 matches 3,265/3,265 trade IDs, and outcomes agree 110/110.
6. **Ladder rungs are simulated independently**: each rung sees the full displayed size, and rungs are not netted against each other's fills. With 5–10 share asks this overstates fills for multi-rung ladders, which only makes the negative ladder result conservative.
7. **D = 300 kept as primary** although the live probe measured send→match p50 161 ms. D = 160 is reported beside it (−16.2 vs −15.7¢).
8. **The 1h recorder missed the 11-29 22:00 window and most of 23:00's pre-window book** (started 23:01). The frozen dev starts at 11-30, so no registered day is affected.
9. **The 1h recorder runs in tmux, not systemd**, until the operator installs the unit (no sudo here).
10. **Secret grep before commit 579a15f matched**, on `key` identifiers only (dict keys, `sort_key`, comments). I inspected every hit. There are 0 matches for `secret`, `private` or a 64-hex string. I committed after that inspection rather than stopping. The same happened before the final commit: hits were the words "keys", "secret" and "private" in this report's prose and the `key` / `win_key` identifiers in `history_table.py`, with no 64-hex string.
11. **`history_table.py` fix after its first run** (a list could not be negated as a mask: crash, no output). I also added the pooled-by-time summary after seeing the per-cell table. It is descriptive and selects nothing.
12. Heavy jobs ran under `systemd-run --user --scope -p MemoryMax=1500M -p CPUQuota=60% nice -n 19`, one at a time, one hour file at a time. The history puller ran at 1.2 s/request, under the 1 req/s cap (a first launch was killed before it wrote anything).
