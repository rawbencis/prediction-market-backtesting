# Tokyo 2026-12-01: late favourite (LF1), cheap side (CS1), hour-end pair (HP1) on Lighter

Branch `research/lighter-late-fav` (from `research/lighter-trend-ladder` @c0a33d2), worktree `~/late-fav`. Code `lf1/`,
tables `reports/tokyo/tables-1201/`. Paper research only: no orders, keys or accounts; nothing from 2026-11-28 on was read.

## Verdict

- **CS1 (cheap side): CLOSED.** The rule nets **+0.65¢/share [−0.95, +2.36]** on 1,626 pessimistic dev fills (D = 160, 5 sh, pooled). That is under the +1.0¢ bar, so there is no `CS1_plan.json`. The 10 s snapshot of the 20–40¢ band at spread ≤ 2¢ is +2.26¢ [−0.39, +4.69], the mirror of TL1's overpriced favourites. A rule that has to take the first touch fills only 65% of the time and keeps a quarter of that edge.
- **LF1 (late favourite, 15m): CLOSED by the frozen stop rule.** **0 of 186** cells with ≥ 100 pessimistic dev fills net ≥ +1.5¢ (0.10 expected by chance). The best is +0.89¢ [−3.7, +5.4], and every pooled fair-value cell is −2.5 to −5.0¢. The cause is the registered fair value. **Chainlink's 1 s candles are smoothed: σ per √s from 120 s returns is 5.8× the σ from 1 s returns**, so the brief's model is about 6× overconfident at 2 minutes (p ≥ 0.99 wins 80%). A post-hoc run with a horizon-matched σ (dev only, never picked) is still overconfident, and Lighter's book mid tracks the outcome better than the model does. The holdout is not opened.
- **HP1 (hour-end pair): identity holds; plan frozen, forward test pending.** Up(`lo`) + Down(`hi`) paid ≥ $1 on **1,502 / 1,502** asset-hours (10-27..11-27), and $2 on 41.0%. Both markets used the same settlement price on 1,502 / 1,502. In history, 19 of 408 pair-capable 1h prints could have been completed under $1 at the 15m ask, from 4 hours (12 of them in one BTC hour). Dev = first 8 full days from 12-05; holdout = the next 8.
- **Blocker for every forward test: disk.** 32.0 GB is free and the 1h recorder exits below 20 GB. At the box's ~8–12 GB/day it stops around **12-02 / 12-03**, before HP1's first dev day (12-05). The 15m recorder (`~/lighter-shadow/lighter_rec.py`) has no disk guard and would run until the disk is full (~12-04 / 12-05), on a box running live bots. The operator needs to free about 70 GB or move the recorders (see Disk).

## Order of work and frozen files

| file | commit | when |
|---|---|---|
| `frozen/LF1_plan.json` | 9f82152 | before any LF1 dev run **and before Part 0** (deviation 1) |
| `frozen/LF1_closed.json` | 725ee1e | after the dev grid; stop rule fired, no pick |
| `frozen/HP1_plan.json` | d3b7d87 | before any forward day exists (first dev day 12-05) |

No `CS1_plan.json` (CS1 failed its bar) and no `LF1_pick.json` / `HP1_pick.json`.

## Validation (before reading LF1 dev)

**V1, synthetic, book = fair value with no lag** (4,000 windows; 1 s GBM candles with a σ schedule the book knows; 2¢ spread; trailing-σ model as frozen; `lf1_sim.simulate`). At the true probability at the match, every cell nets −(half-spread + fee) **within 0.0004¢** (165 cell × D combinations with ≥ 20 fills). On realised outcomes the plain fill gives −0.82¢ [−1.79, +0.09] against −1.16¢ expected. The pessimistic fill realises −2.66¢. Its +100 ms re-check is look-ahead by design: on a book that reprices every 250 ms it keeps 49% of fills and selects paths that moved against us, costing about 1.5¢. TL1 measured it keeping 99.3% of fills on real books, so the haircut there is far smaller.

**V2, book lags fair value by 2 s.** Fair-value cells at the true probability: mean +7.1¢ at D = 160 and +5.8¢ at D = 1000, then **−1.11¢ at D = 2500 and −1.27¢ at D = 3000** (= −cost, diff +0.05 / −0.10¢). Every FV cell at D = 160 has a realised CI above 0. The pipeline finds a lag when there is one and stops finding it once D exceeds the lag.

**V3, real takers' favourite buys (side price ≥ 55¢) on the dev days, from recorded trades:**

| seconds left | trades | windows | mean px ¢ | win | net ¢/sh | 90% CI |
|---|---:|---:|---:|---:|---:|---|
| < 120 (all) | 1,561 | 356 | 82.4 | 0.82 | −0.52 | −6.3, +4.9 |
| < 120, without top-3 | 1,519 | 355 | 82.6 | 0.82 | −0.88 | −6.7, +4.6 |
| < 120, top-3 only | 42 | 25 | 75.2 | 0.88 | +12.6 | −4.0, +22.6 |
| [900, 120) | 12,755 | 902 | 73.0 | 0.74 | +1.22 | −1.2, +3.5 |

TL1's +2.8¢ [+0.7, +5.0] came from all 15m history (API from 10-19 plus recordings to 11-27). On these 10 dev days the late taker edge is not there. The top 3 taker accounts (32.8% of dev taker shares) barely trade the last 2 minutes on 15m (42 trades).

## Part 0: CS1 cheap side (dev 11-11..11-20)

**Calibration at the ask, every 10 s, pooled, [15, 2) min left** (`tables-1201/cs1_calib.csv`; all bands × spread × time × asset):

| ask band ¢ | spread ≤ 2¢ net | ≤ 4¢ | any |
|---|---:|---:|---:|
| 5–10 | +0.71 | −2.06 | −2.47 |
| 10–15 | −0.97 | −0.81 | −1.78 |
| 15–20 | −0.65 | −1.75 | −3.52 |
| 20–25 | +2.49 | +0.73 | −1.90 |
| 25–30 | +2.49 | +1.23 | −1.45 |
| 30–35 | +0.98 | +1.06 | −1.11 |
| 35–40 | +3.01 | −0.17 | −2.13 |
| 40–45 | +0.65 | −1.13 | −2.54 |
| 45–50 | +0.14 | −1.07 | −2.69 |
| **20–40 (brief)** | **+2.26 [−0.39, +4.69]**, 8,392 samples, 809 windows | +0.68 | −1.64 |

By asset at ≤ 2¢, 20–40: BTC +2.69 [−0.55, +5.72], ETH +1.63 [−1.52, +4.71]. By time: [15,10) +2.08, [10,5) +2.80, [5,2) +0.73.

**Rule** (first row with ≥ 2 min left, side ask in [20, 40]¢, spread ≤ 2¢, IOC at the ask, hold; one per window × side):

| D | size | fill | scope | triggers | fills | fill rate | mean px ¢ | win | net ¢/sh | 90% CI | $/day | days + |
|---|---:|---|---|---:|---:|---:|---:|---:|---:|---|---:|---|
| **160** | **5** | **pess** | **pooled** | 2,485 | **1,626** | 0.65 | 36.4 | 0.373 | **+0.65** | **−0.95, +2.36** | +5.3 | 6/10 |
| 160 | 5 | plain | pooled | 2,485 | 1,881 | 0.76 | 36.3 | 0.370 | +0.50 | −0.97, +1.96 | +4.7 | 5/10 |
| 160 | 5 | pess | btc | 1,268 | 872 | 0.69 | 36.7 | 0.365 | −0.44 | −2.45, +1.57 | −1.9 | 2/10 |
| 160 | 5 | pess | eth | 1,217 | 754 | 0.62 | 36.1 | 0.382 | +1.91 | −0.20, +4.06 | +7.2 | 7/10 |
| 160 | 30 | pess | pooled | 2,485 | 1,615 | 0.65 | 36.4 | 0.372 | +1.09 | −0.66, +2.89 | +44.7 | 7/10 |
| 300 | 5 | pess | pooled | 2,485 | 1,508 | 0.61 | 36.3 | 0.363 | −0.19 | −1.93, +1.60 | −1.4 | 4/10 |

The rule enters near the top of the band (mean 36¢): the first touch is usually the side sliding down from ~40¢. A recorded taker took our ask first on 3.0% of triggers. **+0.65 < +1.0¢ → CLOSED.** The ETH-only and 30-share rows are a few of many slices and were not chosen in advance.

## Part A: LF1 late favourite (dev 11-11..11-20)

Dev: 1,839 windows with outcomes (6 dropped for a missing strike candle, 83 without outcome, 11-11 partial), 28,722 trigger records, 1,017 windows with ≥ 1 trigger.

**Grid:** 495 cells = (24 FV + 9 control specs) × 5 buckets × 3 scopes at D = 160, 5 sh, pessimistic; 371 non-empty, **186 eligible** (≥ 100 fills). **0 net ≥ +1.5¢, 2 net ≥ 0, 0 lower bound > 0; chance expectation 0.10** (null = priced at the side mid at the match, each cell's own SE).

**Pooled, all seconds-left (selected rows; all 495 in `tables-1201/lf1_dev_cells.csv`):**

| spec | triggers/day | fill plain | fill pess | fills | net ¢/sh | 90% CI | plain | D300 | 30 sh | $/day 5 sh | $/day 30 sh | days + | taker hit first |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|---:|
| FV P60 X2 W5 | 101.7 | 0.74 | 0.65 | 656 | −3.12 | −5.42, −0.89 | −3.04 | −3.17 | −3.30 | −10.2 | −62.7 | 2/10 | 0.4% |
| FV P60 X10 W30 | 71.5 | 0.69 | 0.59 | 418 | −2.48 | −5.69, +0.59 | −3.69 | −3.25 | −2.71 | −5.2 | −32.4 | 4/10 | 1.3% |
| FV P80 X4 W30 | 83.9 | 0.72 | 0.62 | 517 | −3.96 | −6.88, −1.21 | −4.42 | −3.88 | −3.93 | −10.2 | −59.0 | 2/10 | 0.7% |
| FV P80 X10 W30 | 67.4 | 0.70 | 0.59 | 399 | −2.63 | −5.95, +0.68 | −4.37 | −2.51 | −2.92 | −5.2 | −33.6 | 3/10 | 1.2% |
| FV P90 X2 W5 | 95.4 | 0.75 | 0.67 | 637 | −3.92 | −6.24, −1.62 | −4.02 | −3.63 | −3.95 | −12.5 | −73.0 | 1/10 | 0.0% |
| FV P90 X10 W30 | 63.7 | 0.71 | 0.60 | 383 | −3.59 | −7.24, −0.17 | −5.22 | −3.50 | −3.96 | −6.9 | −43.6 | 3/10 | 1.3% |
| CTRL 120 s, ask ≥ 90 | 169.6 | 0.95 | 0.92 | 1,562 | −14.19 | −15.38, −13.09 | −14.06 | −12.44 | −14.39 | −110.7 | −668.3 | 0/10 | 0.4% |
| CTRL 60 s, ask ≥ 80 | 100.6 | 0.85 | 0.81 | 810 | −22.80 | −24.72, −20.84 | −21.43 | −21.95 | −22.83 | −92.3 | −551.0 | 0/10 | 0.5% |
| CTRL 30 s, ask ≥ 90 | 22.3 | 0.72 | 0.62 | 138 | −23.41 | −28.59, −17.73 | −21.38 | −25.13 | −23.59 | −16.2 | −97.1 | 2/10 | 1.8% |

**Top 10 eligible cells by lower bound:**

| spec | bucket | scope | fills | net ¢/sh | 90% CI | days + | 2nd look 11-21..27 net |
|---|---|---|---:|---:|---|---|---:|
| FV P60 X10 W30 | [120,60) | eth | 192 | +0.89 | −3.71, +5.39 | 5/10 | −2.95 |
| FV P60 X10 W30 | all | eth | 195 | +0.05 | −4.79, +4.57 | 5/10 | −2.44 |
| FV P60 X2 W30 | [120,60) | eth | 293 | −1.72 | −4.90, +1.67 | 4/10 | −2.23 |
| FV P60 X2 W30 | all | eth | 298 | −1.81 | −5.04, +1.39 | 4/10 | −1.90 |
| FV P60 X2 W5 | all | eth | 304 | −1.81 | −5.10, +1.49 | 3/10 | −2.80 |
| FV P60 X4 W30 | [120,60) | eth | 248 | −1.44 | −5.19, +2.39 | 4/10 | −3.18 |
| FV P60 X2 W30 | all | pooled | 654 | −3.28 | −5.40, −0.95 | 2/10 | −3.62 |
| FV P60 X2 W5 | all | pooled | 656 | −3.12 | −5.42, −0.89 | 2/10 | −4.55 |
| FV P60 X2 W5 | [120,60) | eth | 299 | −2.11 | −5.43, +1.10 | 3/10 | −3.06 |
| FV P60 X2 W30 | [120,60) | pooled | 641 | −3.13 | −5.50, −0.84 | 2/10 | −3.94 |

**By seconds left.** Almost every FV trigger fires at the first event of the last 120 s (e.g. FV P80 X4 W30: 812 in [120,60), 23 in [60,30), 4 in [30,10), 0 in [10,0)). The condition is already met when the window opens because the model is overconfident, not because a quote lagged. The [60,0) buckets are nearly empty for every FV spec. **Taker hit first:** 0–2.6% of triggers across pooled cells, so a recorded taker rarely took our ask inside the 160 ms. Of those that did, the top-3 accounts were 0–33% (≤ 15 hits per cell). **Controls** lose 13–25¢: in the last 2 minutes the 15m book is often very wide (median spread 27¢ at the 120 s control trigger, ≥ 50¢ on 43%), so "ask ≥ 70¢" buys the losing side at 99¢ as often as the favourite.

**Why it fails: the fair value.** Chainlink 1 s candles (dev, 11-15) give σ per √s by return horizon:

| horizon | 1 s | 5 s | 30 s | 60 s | 120 s | 300 s |
|---|---:|---:|---:|---:|---:|---:|
| BTC | 2.03e-5 | 3.69e-5 | 8.30e-5 | 1.05e-4 | 1.17e-4 | 1.27e-4 |
| ETH | 2.40e-5 | 4.37e-5 | 9.84e-5 | 1.24e-4 | 1.40e-4 | 1.49e-4 |

24.5% of 1 s returns are exactly 0. The feed is smoothed, so 1 s returns understate 2-minute variance about 34×. Under the registered σ, triggers with p ≥ 0.99 won 80% (n = 13,999 records), and p 0.80–0.90 won 62%.

**Post-hoc diagnostic (dev only, never picked, no frozen file):** the same grid with σ from overlapping 120 s returns over the trailing W minutes, fixed at e + 780. It is still overconfident (p 0.80–0.90 → 61%, p ≥ 0.99 → 86%), and the book mid (0.63 / 0.82 in those bands) is closer. 134 eligible cells, 2 clear +1.5¢ (0.31 expected), both ETH, FV P60 X10 W5, +2.0¢ [−4.6, +8.7], 0 with lower bound > 0 (`tables-1201/lf1_diag_h120_cells.csv`). A Chainlink-diffusion fair value does not beat Lighter's 15m book in the last 2 minutes. When the two disagree, the model is usually the one that's wrong.

**Second look 11-21..11-27 (labelled; run after `LF1_closed.json`):** dev and second-look net correlate at 0.89 across the 186 eligible cells, and every top-10 dev cell is negative there (right-hand column above).

## Part B: HP1 hour-end pair

### Identity check, 2026-10-27..11-27 (`lf1/hp1_identity.py`)

Source: the public events API (`metadata.start_price`, `settlement_price`, order-book `outcome`), 2 × 768 hours. The 1h series starts 10-27 17:00, so 34 asset-hours have no 1h market.

| check | result |
|---|---|
| asset-hours with both markets settled | 1,502 |
| same settlement price (1h vs last 15m) | **1,502 / 1,502** (same Chainlink feed id 1,502 / 1,502) |
| 1h outcome = (end ≥ start) / 15m outcome = (end ≥ start) | 1,502 / 1,502 and 1,502 / 1,502 |
| **Up(lo) + Down(hi) paid ≥ $1** | **1,502 / 1,502**; paid $2 on 616 (41.0%); paid 0 on 0 |
| strikes equal | 0; strike gap median 22.9 bp, p90 82.3 bp |
| API prices vs recorded candles (ts = T, T+2700, T+3600), 11-11..11-27 | exact on 776 / 776 hours (max diff 0.0 bp) |

No exception, so the two settlement instants are the same.

### Descriptive, 1h trades in the last 15 minutes, 11-11..11-27 (`lf1/hp1_desc.py`; selects nothing)

1,611 1h taker trades ($229k) fell in the last 15 minutes of their hour. 1,245 had the matching 15m side's ask on the recorded book (the rest had a one-sided 15m book). For **408** of them the side bought has a pays-≥-$1 partner: 1h Up needs the 1h strike to be `lo`, 1h Down needs it to be `hi`. The other direction only forms the opposite pair, which pays 0 between the strikes.

| | value |
|---|---|
| pair cost (print + fee + 15m partner ask + fee), 408 trades | median $1.444, min $0.924 |
| **trades completable under $1** | **19** (5,316 shares), from **4 hours** |
| cents under $1 | median 2.84, max 7.64 |
| minutes left | median 0.53 (12 of 19 in BTC 11-23 20:00's last 31–38 s, strikes 0.3 bp apart) |
| print − fair 1h price (15m mid ± P(between)), 1 s σ / 120 s σ, 844 two-sided | median −4.0 / +0.35¢; median abs gap with 120 s σ 6.8¢ |

| asset | hour | min left | 1h side @ ¢ | shares | K1 | K2 | 15m partner ask ¢ (size) | cost $ | ¢ under $1 |
|---|---|---:|---|---:|---:|---:|---|---:|---:|
| eth | 11-13 23:00 | 10.0 | down @ 20 | 10 | 1925.73 | 1922.60 | 72 (30) | 0.924 | 7.64 |
| eth | 11-13 23:00 | 15.0 | down @ 37 | 5 | 1925.73 | 1922.60 | 58 (999) | 0.955 | 4.52 |
| btc | 11-23 20:00 | 0.51–0.63 | down @ 88–93 | 5–726 (12 prints) | 61194.05 | 61192.11 | 6–9 (744–997) | 0.962–0.991 | 0.88–3.85 |
| eth | 11-21 06:00 | 1.0–2.0 | up @ 98 | 5–544 (3 prints) | 1558.61 | 1609.53 | 1 (5–10) | 0.990 | 0.97 |
| eth | 11-21 01:00 | 1.9 | up @ 87 | 146 / 178 | 1620.02 | 1620.14 | 12 (824) | 0.992 | 0.78 |

These are other takers' prints, not quotes we could have hit. They show the 1h book is sometimes priced away from the 15m book by a few cents near expiry, but only in a handful of hours.

### Replay code and synthetic checks (`lf1/pair.py`)

| case (800 hours each) | hard X0/1/2 attempts | soft X3/5/8 attempts | expected at true P(between) ¢ | pair pays ≥ $1 |
|---|---|---|---|---|
| consistent books | **0 / 0 / 0** | 344 / 93 / 22 | −2.24 (= −spreads − fees) | 100% |
| consistent, strikes within 3 bp | **0 / 0 / 0** | 71 / 37 / 17 | −2.20 | 100% |
| 1h quote lags 3 s | 1,727 / 916 / 479 | 10,193 / 3,383 / 1,004 | **+3.2 … +9.8** | 100% |
| 1h lags 3 s, strikes within 3 bp | 21,968 / 11,977 / 6,695 | 12,892 / 5,188 / 1,767 | **+2.9 … +11.3** | 100% |

Payoff identity on 20,000 random paths: ≥ $1 on 20,000, $2 on 6,561, 0 on 0. With the lag, plain fills net +2.3 … +16.2¢ per pair-share and completed pairs +2.1 … +17.3¢. Pessimistic nets are −1.3 … +4.4¢ because the per-leg +100 ms re-check strands about half the legs on a book that reprices every 250 ms (lone legs about 3× pairs). That is the synthetic book again, but lone-leg risk is real and the plan counts it. `lf1/test_hp1_e2e.py` runs the full forward path (`pair.py run` → `hp1_analyze.py dev`) on 8 synthetic recorder days and writes a pick file to a scratch `frozen/`.

### Frozen plan (`frozen/HP1_plan.json`, d3b7d87)

Window [T+45, T+60), BTC and ETH, strikes from the recorded candles (= the markets' start prices on 776/776 history hours). Cells: hard X ∈ {0, 1, 2}¢, soft X ∈ {3, 5, 8}¢ (P(between) with the horizon-matched σ, deviation 4) × pooled/BTC/ETH. Both IOCs at once, D = 160 (300 beside), per-leg pessimistic fill as LF1, size = smaller displayed size ≤ 30, lone legs held and counted, re-trigger only on a changed quote ≥ 1 s later. Hedge view: LF1's central cell FV P80 X4 W30 in each hour's last window, with the completing 1h side, its ask and the combined cost (descriptive). Stop: no dev cell with ≥ 20 pairs at ≥ +1.5¢ per pair-share. Pick: highest dev lower bound among cells with ≥ 20 pairs. **PASS:** holdout ≥ +1.5¢ per pair-share incl. lone legs, lower bound > 0, ≥ 30 pairs, ≥ $2/day.

## Forward commands

**HP1 dev: after 2026-12-13 00:30 UTC** (dev = first 8 days from 12-05 with both recorders full; 12-05..12-12 if none fail; the helper exits 2 until 8 exist):

```bash
cd ~/late-fav   # branch research/lighter-late-fav
C='systemd-run --user --scope -q -p MemoryMax=1500M -p CPUQuota=60% nice -n 19'
D=$(python3 lf1/fullday.py hp1-dev) || exit
for d in $D; do $C python3 lf1/pair.py run $d --mode dev; done
$C python3 lf1/hp1_analyze.py dev --days $D        # writes frozen/HP1_pick.json or HP1_closed.json
git add frozen/HP1_pick.json frozen/HP1_closed.json 2>/dev/null; git commit -m 'HP1 dev pick'; git push   # before the holdout
```

**HP1 holdout: after 2026-12-21 00:30 UTC** (next 8 full days; 12-13..12-20 if none fail), only once `frozen/HP1_pick.json` is pushed:

```bash
cd ~/late-fav
H=$(python3 lf1/fullday.py hp1-hold) || exit
for d in $H; do $C python3 lf1/pair.py run $d --mode hold; done
$C python3 lf1/hp1_analyze.py hold --days $H
```

**LF1 holdout: not run** (closed). For the record, the code path would be `python3 lf1/fullday.py lf1` (first 14 full 15m days from 12-05, so 12-05..12-18, readable after 12-19 00:30 UTC), then `lf1/lf1_sim.py --hold --pf1-read-confirmed` and `lf1/analyze.py hold`. Both refuse without `frozen/LF1_pick.json`, which does not exist.

**TL1H** (unchanged, from `frozen/TL1H_plan.json`): dev after 2026-12-21 00:30 UTC, holdout after 2027-01-11 00:30 UTC. HP1 dev and holdout both fall inside TL1H's dev period, so TL1H's holdout stays closed.

## Recorders and disk (2026-12-01 15:10 UTC)

| | state |
|---|---|
| 15m recorder | alive, `~/lighter-shadow/lighter_rec.py` (pid 3570579, up 20 d), writing `~/lighter-data/2026-12-01/` |
| 1h recorder | alive, tmux `tl1:rec1h`, `tl1/lighter_rec_1h.py` (pid 899307, up 1 d 15 h); `rec.log` `last_err=None` |
| free disk | **32.0 GB** (`/`, 93% used) |
| Lighter data | 15m ~55 MB/day, 1h ~33 MB/day: negligible. The drain is elsewhere on the box (~8–12 GB/day per the 11-27 and 11-30 notes) |
| 1h recorder floor (20 GB) | ~1–1.5 days → **exits ~12-02 15:00 .. 12-03 05:00 UTC** |
| 15m recorder | no disk guard: runs until the disk is full (~12-04 .. 12-05), which would also hit the live services |

**HP1 cannot get a single full day (first dev day 12-05) unless the operator frees space before ~12-02 15:00 UTC and restarts the 1h recorder if it has exited.** I did not delete or move anything.

## Deviations from the brief

1. **LF1 plan frozen before Part 0.** CS1's 5–50¢ calibration includes the last 2 minutes, which mirror LF1's favourite cells, so LF1's grid was pushed (9f82152) before any of it was read.
2. **LF1 τ** = (e + 900) − ts of the last candle received, i.e. the part of the settlement path still unknown, rather than wall-clock seconds left (registered in the plan).
3. **LF1 "row"** = every 15m book row **or** candle arrival in the last 120 s (registered); "the quote must still show the size" = the filled quantity (registered).
4. **HP1 soft σ** is horizon-matched (120 s returns, trailing 30 min, fixed at T+45), not LF1's 1 s-return σ, because of the measured 5.8× smoothing (registered with the numbers in `HP1_plan.json`). The 1 s figures are reported beside it in the descriptive table.
5. **HP1 re-trigger rule and pair-share denominator** were unspecified. Registered: re-trigger on a changed quote ≥ 1 s later; net per pair-share = Σ pnl / Σ Q over attempts with ≥ 1 leg filled.
6. **HP1 hedge view** uses LF1's central frozen cell (FV P80 X4 W30), because LF1 has no pick.
7. **HP1 pick rule** follows the brief literally: the pick is the highest lower bound among cells with ≥ 20 pairs, even if it is under +1.5¢ itself (stop only if no cell clears). The holdout bar still requires +1.5¢.
8. **LF1 second look** was run after `LF1_closed.json`, so it influenced nothing.
9. **V1's realised check** holds for the plain fill. The pessimistic fill is look-ahead conservative by construction (−1.5¢ on a synthetic book that reprices every 250 ms), reported above rather than hidden.
10. **CS1** has no frozen file (it missed its bar). Its forward holdout would have been LF1's 14 days.
11. **Data read:** `~/trend-ladder/tl1/cache/hist/trades.jsonl` (read only, for 1h prints to 11-27) and the public events API (≈ 95 requests at 1.2 s, cached in `lf1/cache/`, git-ignored). Nothing from 11-28 on; no 1h book P&L.
