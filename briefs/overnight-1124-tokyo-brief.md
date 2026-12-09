# Overnight brief: Tokyo box, night of 2026-11-23 → 24 (UTC)

You are Claude Code on the Tokyo research box (ap-northeast-1). Work unattended until **06:00 UTC**, then make sure the report exists. A sister session runs on the Dublin recorder box tonight; you cannot talk to it. Section T3 uses a grid both sessions share: keep its definitions exactly, so the two reports can be merged tomorrow.

**Goal.** Finish a conclusive assessment of Polymarket 5m/15m crypto up/down markets and the Lighter 15m binaries beside them. About 27 strategy families are already closed. The bar is +1¢/share net at our real speed. A clean negative is a result; an underpowered "maybe" is not.

## Hard rules
1. **No trading.** No orders, cancels, signing or order probes. Do not read or print credentials, `.env` files, SSM parameters or wallet keys.
2. **This box runs live money** (Octopus, poly-maker) and recorders (`updown-rec`, the Lighter recorder). Never start, stop, restart, edit or reinstall a service, timer or cron entry. Read outputs only. Never run git or python from `~` (the live Octopus checkout is there); `cd` into a research checkout first.
3. **One heavy job at a time**, under `systemd-run --user --scope -q -p MemoryMax=1500M -p CPUQuota=80% nice -n 19 …` (if user scopes are unavailable, use `prlimit --as`). Check `free -m` and `uptime` first; lower the cap if under 3 GB is free. Stream files, never load a whole day. If the recorder's lag line grows, stop and wait.
4. **Do not read registered results:** `~/rd3-res`, `~/mom-res`, `~/breakout-res`, anything named `rd45`.
5. **Network:** public market data only (Gamma, CLOB public reads, data.binance.vision, Lighter public API), at most 2 requests/s. No authenticated endpoints.
6. **Freeze before holdout.** Every rule goes to `frozen/<name>.json` and is committed before its holdout is opened. Holdouts are read once.

## Method
- ¢/share net against settlement, plus markouts at 1 s, 5 s, 30 s. 90% intervals by resampling windows. Fills/day. Maker rebate = 0.
- **Fees now** (since 2026-11-20 23:59 UTC): Polymarket taker 0.05·p·(1−p) on BTC 5m and 15m, 0.01·p·(1−p) on every other crypto market, maker 0. Lighter taker 0.01·p·(1−p), maker 0. Verify one live market of each type from Gamma `feeSchedule` and say what you found.
- **Polymarket execution, `live` scenario:** book seen +9 ms; post +55 ms on a calm book, +190 ms if the best prices moved in the last 1 s; cancel +90 ms; taker hold 150 ms; queue behind all displayed size; strict fills (a print through our price fills at most its own size). This box's Polymarket recording arrives ~116 ms late: replay in exchange time and apply `live` as if from Dublin.
- **Taker realism.** Live, taker orders sent on a move filled ~11% of the time and 1.4¢ worse than the ask seen. For every taker cell also report a pessimistic fill: the quote must still show ≥ 5 shares 100 ms after the match time, else no fill.
- Count every cell you look at and say how many would clear 2 SE by chance. For each test, state the smallest edge it could have detected (about 2.5 SE).
- Write the report as you go, one section per finished task.

## Closed today, do not rerun
- **Bids below the best bid** (`candle_count.py offset`, 17,343 June–July windows): −2.42¢ joining, down to −3.03¢ at 7 ticks, strict; −2.20 to −2.54¢ loose. A fair market reads −2 / −1. Deeper is worse in every price band.
- **Buy the side with the run once its bid confirms** (`candle_count.py confirm`): run of 3+ is 0 at the trigger and −0.5 to −1.5¢ at 500 ms. Run of 5+ reads +0.9 to +1.95¢ at 500 ms for 70–85¢, z ≤ 1.3, 416–555 buys, among 56 cells. About 8 events a day. Not a candidate.

## Tasks, in priority order

### T0. Inventory (15 min)
Research checkouts with branch, unpushed commits and untracked research files. Data directories with date ranges: `~/shadow-rec`, `~/lighter-data`, `~/stwf2-cache`, the Binance 1 s klines from `btc_overlay.py fetch`, `~/onetouch-mm/research/onetouch_mm/data`, `~/poly-smart-flow/data`, `~/rd3-live`. Disk and RAM.

### T1. Lighter × Polymarket arb above 4¢: registered holdout
`lighter_eval.py report --lt ~/lighter-data --pm ~/shadow-rec --since 2026-11-13` was killed for memory tonight. Make it process one day at a time (per-day result files, then aggregate). Before reading the holdout, check the per-day path reproduces the 11-11..12 interim (> 4¢, 500 + 500 ms: BTC +4.02¢/share, +$353/day; ETH +4.03¢, +$229/day).

Frozen 2026-11-12 18:50 UTC, unchanged:
- Start when the pair costs more than 4¢ under $1 after both fees. Lighter leg matches 500 ms after the trigger at the trigger price or better; Polymarket hedge 500 ms after that at its prevailing ask; 5 s pause after a fill; clip = the smaller displayed size, capped at 200 shares.
- Holdout: windows starting on or after 2026-11-13 00:00 UTC. Fees as in force for each window.
- **Pass, all of:** 90% range above 0 on both BTC and ETH at 500 + 500 ms; positive on both at 1 s + 1 s; not mostly from the last 2 minutes; settlement agreement ≥ 99.5%.

Descriptive rows beside it: the delay grid 250 + 250 ms to 2 + 2 s; Lighter hold 300 and 140 ms; by day; before and after the fee change; share of fills where a real Lighter taker hit the same side within 1 s; share of quotes from maker 712772; whether the Lighter quote was still displayed 300 and 500 ms later.

### T2. Two legs that never communicate (operator's idea)
Leg P trades Polymarket BTC and ETH 15m from Dublin. Leg L trades the same window on Lighter from Tokyo. **Each leg may use only its own venue's book and prints, the window clock, and parameters fixed before the window.** Neither sees the other venue or the other leg's fills. A window's result is both legs settled together; re-check Lighter vs Polymarket settlement agreement on the full sample.

Families (write the grid to `frozen/` before the dev run):
- **A. Static resting pair.** P rests a post-only bid on UP at a; L rests a bid on DOWN at b (a sell of Up at 1 − b). a + b ∈ {0.99, 0.98, 0.96, 0.94}; split symmetric, and anchored to each venue's own mid at posting. Posted at T + {5, 60, 300} s, resting to 30 s before the close. Variant: each leg cancels at a fixed clock time if unfilled.
- **B. Mirrored reactive rule.** Both legs run the same local trigger on opposite sides: own-book mid moved ≥ x¢ within w seconds, x ∈ {2, 4}, w ∈ {1, 5}. Variants: P follows the move and L fades it; P fades and L follows. Taker and maker entry.
- **C. Local staleness.** L takes a Lighter quote that looks stale on Lighter's own evidence (quote unchanged ≥ s ms while Lighter prints or the opposite side moved ≥ x¢). P independently takes or joins the opposite side on the same kind of local evidence.
- **D. Guessing the partner.** Each leg assumes its partner filled if and only if its own venue's price traded through the partner's known resting price. On "partner filled, I didn't" it crosses the spread to complete; on "I filled, partner can't" it exits. **Measure the guess directly:** how often the inferred partner state is wrong, and what each wrong guess costs.

Execution: leg P = `live` above. Leg L = feed +3 ms, post 0 ms, taker hold 300 ms (also 140), cancel 300 ms (also 0); fills only from recorded Lighter taker trades, strict = a trade through our price.

Per cell: windows with both, one or no legs filled; pair cost; P&L of paired windows vs one-leg windows; unhedged shares at settlement; settle ¢/share with interval; 1 s and 5 s markout per leg; $/day at 5 and 50 shares given displayed size.

Three benchmark rows decide whether pairing does anything:
1. the communicating arb from T1 on the same days;
2. each leg alone;
3. **placebo:** the same legs re-paired across different windows at random. If the paired result is no better than the placebo, the legs are not hedging each other.

Dev 2026-11-11..17, holdout 11-18 to the last complete day. Freeze at most 3 cells.

### T3. Level map on June–July (shared grid; Dublin runs it on November)
Does the book misprice the *level* of the underlying, by volatility regime? Reuse `btc_overlay.py`, `fair_map.py`, `calibration.py` (`~/lighter-flips`, `~/pair-gap-scan`).

Shared definition, one settled BTC 5m window as the unit:
- Sample every 5 s from 10 s after the open to 10 s before the close. For each side s, with data available by then:
  - d = 1e4·ln(S/K), signed toward s (bp).
  - σ_l = st. dev. of 1 s log returns of S over the previous 30 min; σ_s = the same over the previous 60 s.
  - τ = seconds left. z = d / (σ_l·√τ_eff). r = σ_s / σ_l.
- Buckets. z: ≤ −2, (−2, −1], (−1, −0.3], (−0.3, 0.3], (0.3, 1], (1, 2], > 2. τ: [10, 60), [60, 120), [120, 180), [180, 290]. r: < 0.7, [0.7, 1.4], > 1.4. 84 cells.
- Trade: taker BUY of s, one per window per cell (the first sample in the cell), ≥ 5 shares shown. Fee 0.05·p·(1−p) in both periods so they compare.
- Per cell: windows, mean ask, mean mid, mean Φ(z), win rate, edge_mid = win − mid, edge_net = win − ask − fee, each ± SE by window, fill rate.
- **Named cell W** (the pattern of wallet `0xcca3d4`): d from +5 to +20 bp, τ in [120, 290], |move of S over the last 1 s| < 0.5 bp, ask ≤ mid + 1¢. Report it within each r bucket.

Tokyo specifics: S = Binance spot 1 s close; K = S at the window's open second; τ_eff = τ (snapshot settlement then); ask = the one standing 250 ms after the sample. Data `~/stwf2-cache` (17,343 windows). Dev = before 2026-07-19 without 06-01..03; holdout 07-19..31 (already used by earlier studies; say so). Freeze at most 3 cells: dev edge_net > 0 at |t| ≥ 3 with a same-sign neighbour.

Also: out-of-sample log-loss of `logit(mid) + z + z·[r < 0.7] + z·[r > 1.4]` against `logit(mid)` alone (Study 3 found −0.0001 with one 300 s volatility). And edge_mid of favourites (z > 0.3) by 6-hour UTC block.

### T4. 1h, 4h and daily up/down (never tested)
1. Discover BTC and ETH hourly, 4h and daily up/down markets through Gamma (find the slug pattern; do not assume it). Quote the resolution source of one market of each type.
2. History: for the last 60 days of BTC 1h markets, pull the UP token's public price history at 1-minute fidelity (CLOB `prices-history`; check the docs for parameters and for what price it reports) and the winners; Binance 1m klines from data.binance.vision. Calibration by z = ln(S/open)/(σ√τ), σ from the trailing 24 h of 1m returns, with the r split (trailing 60 min vs 24 h); minutes left [50, 60), [30, 50), [10, 30), [2, 10). Report price against win rate and edge_mid per cell ± SE by market.
3. Tonight: poll the public order book of the live BTC and ETH 1h, 4h and daily markets every 10 s until 05:00 UTC, as a child of your session under the memory cap, at most 1 request/s in total. Report spread, size at best, depth to 3 ticks, update and trade rate by time left, beside BTC 15m from `~/shadow-rec` over the same hours.
4. Verdict: is there a mid-level miscalibration larger than the measured half-spread plus the fee (0.25¢ at 50¢)? If the history endpoint can't support step 2, say so. A candidate needs a recorder first: write its spec, do not install it.

### T5. Quick closers
- **R-D3 live attempts against the book.** `~/rd3-live/events.jsonl` (`fill` and `nofill` rows with `T`, `slug`, `side`, `limit`, `size`, `t_send`, `t_ack`; this is live data, not the registered shadow). From `~/shadow-rec` BTC 5m in exchange time: best ask and size of the token bought at `t_send + 265` ms, `t_ack − 115` ms and `t_ack`. "Present" = ask ≤ limit with size ≥ the order. For fills and no-fills separately: count and share present at each instant, and the ask's move from `T` to `t_ack − 115`. No-fills mostly present means the displayed quotes were not takeable and Dublin would not have helped; mostly gone means it was speed.
- **One-touch market making.** `cd ~/onetouch-mm/research/onetouch_mm && .venv/bin/python replay.py data/`, then `LAT=1 PULL_SIG=3 SIZE=100 QUEUE=trades` and two more settings. Report the spread, settle, unreal, picked and rebate buckets, days covered and fills. Say what two days can and cannot show.
- **Two-sided confirmation** (`~/poly-smart-flow`, if it is on this box): registered `two-sided-confirm-v1` (commit `5fd7890`), window 2026-11-10..21. Read A, B, C and v2 once each with the repo's evaluators and report pass or fail against the registered rule. Work on a backup made with `.venv/bin/poly-smart-flow-backup --destination <dir> <db>` (use the path it prints), never the live database.

### T6. Export to GitHub (start by 05:00 UTC whatever else is unfinished)
1. In each research checkout with unpushed or uncommitted research work (`~/lighter-flips`, `~/lighter-shadow` including `lighter_latency.py`, `~/pair-gap-scan`, `~/martingale-pair`, `~/onetouch-mm`, `~/poly-smart-flow`, tonight's code), commit on its research branch. Before each commit read `git status --short`. Never add recordings, caches, files over 5 MB, `.env`, keys or ledgers. Grep the staged diff for key-like strings and stop on a hit.
2. Create branch `research/overnight-1124-tokyo` in the `prediction-market-backtesting` checkout (from `research/shadow-trades`) and add `reports/tokyo/`: tonight's report and tables, plus text outputs that exist only here (`~/mgp-report.txt`, `~/ohioai/*.txt`, `~/lighter-data/lighter_flips_summary.csv`, the `~/cc` outputs).
3. `git push --dry-run origin <branch>`. If it works, push research branches only: never `main`, never `--force`, never a delete. If authentication fails, do not look for credentials: write `git bundle` files to `~/export/` and put the exact commands for the operator's laptop in the report.

## Deliverable: `~/reports/2026-11-24-tokyo.md`
1. Verdict in at most 8 lines.
2. Summary table, one row per family tested tonight: family | data (days, windows) | cells | best cell (n, edge ¢/share with 90% interval, 1 s markout) | holdout | verdict (CLOSED / OPEN: what is missing / CANDIDATE) | what would reopen it.
3. One section per task, with its tables.
4. Candidates, at most two, each with its frozen JSON, pass and kill criteria for a 14-day shadow, and a minimum-size probe spec. If none, write "none".
5. What was not done, and why.
6. Export status: branches pushed, or bundles and the commands to run.

If the night runs out, T1, T2 and T3 come first; T6 always runs.
