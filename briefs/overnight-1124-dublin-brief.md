# Overnight brief: Dublin recorder box, night of 2026-11-23 → 24 (UTC)

You are Claude Code on the Dublin recorder box (eu-west-1, c7i.large, 2 vCPU, 3.8 GB), in the tmux session that ran the 15m market-making replay (`~/poly-maker-mm`). Tonight's work is mostly outside that checkout: the earlier overnight studies, their code and their reports are in `~/overnight-wt`, `~/lighter-flips`, `~/dublin-retest/repo` and `~/reports/`; read `~/reports/2026-11-18-15m.md` first for the method and the `live` scenario. Your replay harness and strict fill model can be reused where they fit. Work unattended until **06:00 UTC**, then make sure the report exists. A sister session runs on the Tokyo box tonight; you cannot talk to it. Section D2 uses a grid both sessions share: keep its definitions exactly, so the two reports can be merged tomorrow.

**Goal.** Finish a conclusive assessment of Polymarket 5m/15m crypto up/down markets. About 27 strategy families are already closed. The bar is +1¢/share net at our real speed. A clean negative is a result; an underpowered "maybe" is not.

## Hard rules
1. **No trading.** No orders, cancels, signing or `order_probe`. Do not read or print credentials or `.env` files.
2. **Do not disturb services.** Never start, stop, restart, edit or reinstall a service, timer or cron entry (`updown-rec`, `updown-act`, `feeds-rec`, `octopus-shadow`, the nightly evals, anything else). Read outputs only.
3. **One heavy job at a time**, under `systemd-run --user --scope -q -p MemoryMax=800M -p CPUQuota=80% nice -n 19 …`. Stream hour files, never load a day. Nothing heavy between 00:12 and 01:10 UTC. Before starting, check that none of your own replay jobs is still running (`pgrep -af mm_replay`); if one is, let it finish and do light tasks until it ends.
4. **Do not read registered results:** `~/rd3-res`, `~/mom-res`, `~/breakout-res`, anything named `rd45`. Do not run the frozen F7i rules (F7i-A, F7i-B) on BTC 5m data from 2026-11-18 on.
5. **Exchange data, narrowed embargo (operator may veto).** Binance, Coinbase, Deribit and Chainlink rows from 2026-11-15 on may be used tonight as *levels* (distance from the strike, volatility) and for the descriptive lead atlas in D4. Still banned: the P&L of any taker or maker rule triggered by an exchange move (anything like R-D3).
6. **Freeze before holdout.** Every rule goes to `frozen/<name>.json` and is committed before its holdout is opened. Holdouts are read once.
7. No Alchemy key. Network: public market data only, at most 2 requests/s.

## Method
- ¢/share net against settlement, plus markouts at 1 s, 5 s, 30 s (mid markouts only while the book is two-sided and more than 30 s remain). 90% intervals by resampling windows. Fills/day. Maker rebate = 0.
- **Fees now** (since 2026-11-20 23:59 UTC): taker 0.05·p·(1−p) on BTC 5m and 15m, 0.01·p·(1−p) on every other crypto market, maker 0. Verify one live market of each type from Gamma `feeSchedule` and say what you found.
- **Execution, `live` scenario** (primary everywhere): book seen +9 ms; post +55 ms on a calm book, +190 ms if the best prices moved in the last 1 s; cancel +90 ms; taker hold 150 ms; queue behind all displayed size; strict fills.
- **Taker realism.** Live, taker orders sent on a move filled ~11% of the time and 1.4¢ worse than the ask seen. For every taker cell also report a pessimistic fill: the quote must still show ≥ 5 shares 100 ms after the match time, else no fill.
- Count every cell you look at and say how many would clear 2 SE by chance. For each test, state the smallest edge it could have detected (about 2.5 SE).
- Write the report as you go, one section per finished task.

## Closed today on the Tokyo box, do not rerun
- Bids 0–10 ticks below the best bid (June–July, 17,343 windows): −2.4 to −3.0¢ strict; deeper is worse.
- Buying the side with a run of same-way closes once its bid confirms: 0 at the trigger, negative 500 ms later; the run-of-5+ cells are z ≤ 1.3 on ~500 buys.

## Tasks, in priority order

### D0. Inventory, preservation, old verdicts (30 min)
1. `ls -la ~/reports`. Copy the verdict section of each of these into section 1 of tonight's report, verbatim: `2026-11-17-overnight.md`, `2026-11-17-f7i-latency.md`, `2026-11-18-live-scenario.md`, `2026-11-18-late-dump.md`, `2026-11-18-alts.md`, `2026-11-19-15m-ladder.md` if it exists, and §9.0 of `~/poly-maker-mm/logs/mm/ABLATION_REPORT.md`. None of them reached the project.
2. Recordings: `df -h`; size per day of `~/shadow-rec`, `~/feeds-rec` and the census; how pruning is done (read the unit or cron, do not edit it). 2026-11-14 is pruned on 11-28. If free space stays above 30% afterwards, hard-link days 2026-11-14..23 into `~/keep/` (`cp -al`, no copy), so the dev and holdout sets survive pruning. Otherwise report the sizes and do nothing.
3. Research checkouts with branch, unpushed commits and untracked research files.

### D1. The profitable wallets, out of sample
`act_rec.py fills --asset btc --tf 5 --wallet … --summary --no-binance`, one day at a time, for `0xcca3d4`, `0xb1d304`, `0x13c621`; and BTC 15m for `0x239e726f`. Days 2026-11-14 to 11-23.
- Per wallet: fills, $, ¢/$ with a 90% interval by market, win rate, by day. Split at 2026-11-16 13:00 UTC: they were selected on data before it.
- `0xcca3d4` after the split: by price band, time left, price − mid, and whether the token's own mid moved in the previous 1 s. Is it still trading the same way?
- **Rule set now:** the level-based lead stays alive only if `0xcca3d4`'s after-split ¢/$ has a market-interval lower bound above 0, or cell W in D2 is positive at 2 SE on both dev and holdout.

### D2. Level map on November, and the final minute (shared grid; Tokyo runs it on June–July)
Does the book misprice the *level* of the underlying, by volatility regime? Reuse `fair_map.py`.

Shared definition, one settled BTC 5m window as the unit:
- Sample every 5 s from 10 s after the open to 10 s before the close. For each side s, with data received by then:
  - d = 1e4·ln(S/K), signed toward s (bp).
  - σ_l = st. dev. of 1 s log returns of S over the previous 30 min; σ_s = the same over the previous 60 s.
  - τ = seconds left. z = d / (σ_l·√τ_eff). r = σ_s / σ_l.
- Buckets. z: ≤ −2, (−2, −1], (−1, −0.3], (−0.3, 0.3], (0.3, 1], (1, 2], > 2. τ: [10, 60), [60, 120), [120, 180), [180, 290]. r: < 0.7, [0.7, 1.4], > 1.4. 84 cells.
- Trade: taker BUY of s, one per window per cell (the first sample in the cell), ≥ 5 shares shown. Fee 0.05·p·(1−p).
- Per cell: windows, mean ask, mean mid, mean Φ(z), win rate, edge_mid = win − mid, edge_net = win − ask − fee, each ± SE by window, fill rate.
- **Named cell W** (the pattern of wallet `0xcca3d4`): d from +5 to +20 bp, τ in [120, 290], |move of S over the last 1 s| < 0.5 bp, ask ≤ mid + 1¢. Report it within each r bucket.

Dublin specifics:
- S = Binance spot as received here. K = the Chainlink 60 s TWAP at the start second from `~/feeds-rec` where it exists (± 2 s), else the mean of S over the 60 s before the start. Report the two subsets separately.
- Settlement is a 60 s TWAP. For τ ≥ 60 use τ_eff = τ − 40. For τ < 60 replace S by ((60 − τ)·R + τ·S)/60, with R the mean of S over the part of the last minute already elapsed, and use sd = σ_l·√(τ³/10800).
- Ask = the one standing at the match time under `live` (taker sent in a calm moment: +9 +55 +150 ms).
- Dev 2026-11-14..18, holdout 11-19..23. Freeze at most 3 cells: dev edge_net > 0 at |t| ≥ 2.5 with a same-sign neighbour.
- If time allows: BTC 15m with τ buckets extended by [290, 600) and [600, 890]; ETH 5m at fee 0.01.

Final minute (requested 2026-11-15, never delivered): BTC and ETH, 5m and 15m, last 60 s. Ask bucket 0.90–0.95, 0.95–0.97, 0.97–0.99 × seconds left 60–40, 40–20, 20–5: windows, win rate, ask + fee, edge_net ± SE. The same bucketed by the TWAP-aware fair value where the Chainlink feed exists.

### D3. Markets repriced by the fee cut
The taker fee on ETH, SOL, XRP and DOGE up/down fell from 0.07 to 0.01 (0.25¢ at 50¢); BTC 5m/15m from 0.07 to 0.05. Earlier taker tables used 0.07.
- Rerun the taker table of `2026-11-18-15m.md` §2d (F1 follow a ≥ $50 print; F5 top-of-book imbalance ≥ 0.8 with spread ≤ 1¢; F6 favourite at 60 s left; late breakout at 60/70/80¢) on each alt, 5m and 15m, and on BTC 5m and 15m, at today's fees, `live` timing, with the pessimistic fill beside it. Polymarket signals only.
- The `bid` join-maker on each alt 5m at rebate 0, for the other side of the same change.
- Dev 2026-11-14..18, holdout 11-19..23; at most 3 frozen cells.

### D4. Lead atlas: Coinbase, Deribit, Chainlink (descriptive, never analysed)
For moves ≥ 2 bp within 500 ms on Binance, Coinbase and Deribit as received here, and for Chainlink ticks: which arrives first, and its lead over the first BTC 5m and 15m book reprice (p25/p50/p75). Share of BTC reprices preceded by a Coinbase or Deribit move by more than 190 ms (our landing delay) and by more than 90 ms (our cancel). No P&L. One paragraph: does any feed give a maker here time to cancel?

### D5. Conditioning and queue
- The `bid` join-maker (60 s, no pull) on BTC 5m and 15m, all recorded days: 1 s markout and settle by UTC hour, by weekday against weekend, and by the r bucket from D2. Is any block's 1 s markout ≥ 0 on both halves of the sample?
- If no ladder report exists: for each BTC 15m maker fill of `0x239e726f`, using the 5-level book in `~/feeds-rec`, classify DEEP (its price existed below the best bid ≥ 30 s before the fill), NEW (first appeared < 1 s before becoming best) or OTHER. Per class: share of fills, markouts at 1 s / 5 s / 30 s, settle with interval. First match census fills to recorded prints and report the time offset, so "just before the fill" is really before it.
- If `~/f7i-live-log` exists: replay the live bot's real orders against the recording. Simulated against live fill rate, queue ahead at landing and 1 s markout. State the correction to apply to earlier maker simulations.
- Cost of volume: for the least-bad maker configs already simulated, ¢ lost per $ of maker notional at rebate 0.

### D6. Export to GitHub (start by 05:00 UTC whatever else is unfinished)
1. Commit unpushed and uncommitted research work on its research branch in `~/overnight-wt` (`research/overnight-1116`, `-1117`, `-1118`), `~/dublin-retest/repo` (`research/dublin-retest`), `~/lighter-flips`, and `~/poly-maker-mm` (`feat/mm-edge-recovery`; copy `logs/mm/ABLATION_REPORT.md` and its summary tables to `research/reports/` if `logs/` is ignored). Before each commit read `git status --short`. Never add recordings, caches, files over 5 MB, `.env`, keys or ledgers. Grep the staged diff for key-like strings and stop on a hit.
2. Create branch `research/overnight-1124-dublin` (from `research/overnight-1118`, or the latest overnight branch) and add `reports/dublin/` with every file in `~/reports/` plus tonight's report and tables.
3. `git push --dry-run origin <branch>`. If it works, push research branches only: never `main`, never `--force`, never a delete. This box has had no GitHub write access: if authentication fails, do not look for credentials. Write `git bundle` files to `~/export/` and put the exact commands for the operator's laptop in the report.

## Deliverable: `~/reports/2026-11-24-dublin.md`
1. Verdict in at most 8 lines, then the old verdicts from D0.
2. Summary table, one row per family tested tonight: family | data (days, windows) | cells | best cell (n, edge ¢/share with 90% interval, 1 s markout) | holdout | verdict (CLOSED / OPEN: what is missing / CANDIDATE) | what would reopen it.
3. One section per task, with its tables.
4. Candidates, at most two, each with its frozen JSON, pass and kill criteria for a 14-day shadow, and a 5-share probe spec. If none, write "none".
5. What was not done, and why.
6. Export status: branches pushed, or bundles and the commands to run.

If the night runs out, D0, D1 and D2 come first; D6 always runs.
