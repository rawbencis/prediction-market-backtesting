# Dublin brief 2026-12-16: re-read the two taker candidates across the 12-18 delay cut

You are Claude Code on the **Dublin recorder box** (`ip-172-31-25-97`), worktree `~/overnight-1214`, branch `research/overnight-1214`. This brief is launched **twice**: run 1 on or after **2026-12-21 00:30 UTC** (interim), run 2 on or after **2026-12-24 00:30 UTC** (final). Check `date -u` first. Before 12-21 00:30: write that in the report and stop. From 12-21 00:30 to 12-24 00:29: run 1. From 12-24 00:30: run 2 (if no run 1 report exists, run 2 simply does everything). Each run: at most **4 hours**, then finish the report, commit, push, stop.

Read this whole brief and `frozen/R2_plan.json` before doing anything. **Do not end your turn to ask a question.** Write it under "Operator decisions", take the most conservative option, carry on.

## Why
The 12-15 corners run (`reports/dublin/2026-12-15-corners.md`, section 7, X2) left two taker candidates that need more NEX days, not money:
- **R1**: BTC 8 bp chase, 5m+15m, with the ETH control leg. Pooled +5.2¢ [+0.6, +10.1] on 161 fills; fresh hours alone +5.8¢ [−4.4, +16.0] on 60.
- **C23 at 4 bp**: taker on the next BTC 5m window before it starts. +8.3¢ [+2.6, +14.2] on 77 fills; its legacy holdout read −0.9¢.

Both cells were picked after looking. Polymarket announced a cut of the crypto taker delay from 150 ms to 100 ms for 12-18 15:00–16:00 UTC (verify that it happened, see Part 0). The question for the operator is one line per cell: **pass, closed or open, in the regime we would trade in (100 ms).**

## The plan is already frozen
`frozen/R2_plan.json` was written by the project thread on 12-16, before any of these rows were read and before period B existed. **Do not edit it.** If something in it cannot be done as written, do the nearest thing, and list it under "Deviations" with the reason. Its periods, match times, bars and diagnostics are the whole scope. No new cells, thresholds, limits, hedge ratios or filters. No rule not named there gets a P&L number.

## Hard rules
All twelve hard rules of `~/overnight-1214/briefs/brief-1214-overnight-nex.md` stand (no orders, no signing, no key files, no `sudo`, nothing running is touched, one heavy job at a time under `systemd-run --user --scope -q -p MemoryMax=700M -p CPUQuota=80% nice -n 19`, one hour file at a time, tmux `-L research`, public data only at ≤ 2 requests/s per host with a disk cache, no background timers to resume you, every number with its n and interval). Changes for this brief:
1. **`~/hourly-rec` is closed, all of it**, and so are `~/feeds-rec` `chainlink` / `twap60` files of 12-16 and later: the H1 holdout (12-16..12-29) is running. Do not run `corners/h1_eval.py`. Do not touch `frozen/H1_cells.json`.
2. **Shadows and R-D3 stay closed**: no log or result of any `shadow-*-SUB-BAR` unit, nothing under `~/rd3-res`.
3. **No recorders, no new WS connections.** This run reads `~/shadow-rec` and fetches winners from public Gamma. Nothing else is needed.
4. **Disk:** write under 1 GB. Report free space at start and end.
5. **Git:** this worktree's branch tracks `origin/research/hourly-rec`, so never plain `git pull`. Start with `git fetch origin && git merge --no-edit origin/research/overnight-1214`. Push with `git push origin HEAD:research/overnight-1214`. Never `--force`. Grep each staged diff for `secret|private|apikey|0x[0-9a-f]{64}` before committing.
6. **Reading `~/feeds-rec` or any recorder `.jsonl.gz`:** the recorder appends a gzip member on every restart, and `gzip.open` fails on a file cut by an unclean stop. Use `gz_lines` from `corners/h1_eval.py` if you need one.

## Part 0. Before any new row (30 minutes)
1. `hostname`, `date -u`, `free -m`, `uptime`, `df -h ~`. Which run this is.
2. **Did the cut happen, and when?** Polymarket's public announcement, changelog or status page: quote it with URL and date. Then the plan's `if_the_cut_moved` clause decides where period B starts. If you cannot confirm it from a public source, say so, keep 12-18 16:00 as announced, and print the 153 ms version beside the 103 ms version everywhere.
3. **Reproduce the old numbers on the old rows** with the code as it is: R1's fresh-hours line (`cache/r1.txt`: 60 fills, controlled +5.76) and the C23 4 bp NEX line of the corners report (77 fills, controlled +8.26). If either does not reproduce, stop that cell, report the difference, do not read new rows for it.
4. **Make the match delay depend on the period** (153 ms before the cut, 103 ms from it; `nex/decay_all.py` already writes `am100` / `as100`; `corners/x2_hedge.py` and `nex/c23_prestart_bn.py` hard-code 153). Add a test. Re-run step 3: the old lines must not change by a digit.
5. Recorder health for each day to be read: Binance and Polymarket rows per hour, gaps above 60 s, feed lag p50 / p90. Hours with a gap are excluded and counted, as the plan says.

## Part 1. The read
Top up `cache/winners.csv` from Gamma first. Then run the two pipelines once per period, as the plan defines them. Print for each cell and period: fills, fills a day, unhedged and controlled mean with the 90% interval, sd, and the plan's diagnostics (ask paid, cents through the seen ask, share filled, 1 s and 5 s markouts, by day, 5m against 15m, quote alive at our match in A against B, the 4 bp chase in B).

**Run 1 (interim):** days up to 12-20 24:00. It can only close R1 (period-B controlled mean ≤ 0). It cannot pass anything. C23 is reported without a decision. Write the result of the rule in the first line so run 2 can read it.

**Run 2 (final):** days up to 12-23 24:00 whatever today's date is. Apply the two bars of `run_2_final` on period B, each once. If run 1 closed R1, do not read R1 again: carry its closing line forward. Then the secondary lines (period A alone, all NEX pooled).

## Part 2. Only if a cell passes in run 2
Do not start anything. Write `docs/<cell>-shadow.md` for the operator: the forward paper shadow that would test it at this box's real latency (the rule exactly as frozen, the unit file, memory and CPU it needs beside the recorders on a 3.8 GB box, what it logs, the number of days and fills that decide it, and the bar). Note in it that R-D3 on dublin 2 trades a BTC 8 bp rule on paper: its NEX-period result is an independent check the operator can read, and you may not.

## What not to conclude
A positive mean with the 90% low below zero is OPEN, not a pass. A pass is a pass on a replay with a modelled match time: the 12-14 run found this box about 50 ms late against the takers who win, and a replay cannot see a queue of faster orders ahead of ours. Say what the read cannot show.

## Output
`reports/dublin/2026-12-21-rereads-interim.md` (run 1) or `reports/dublin/2026-12-24-rereads.md` (run 2):
1. **First lines, plain words:** whether and when the cut happened; one line per cell: PASS, CLOSED or OPEN with the number that decides it (mean, interval, fills, period); whether anything is worth a forward shadow.
2. The tables of Part 1, the diagnostics, the reproduction check of Part 0.
3. Days and hours read, exclusions counted, disk at start and end, deviations from `frozen/R2_plan.json`, operator decisions.
Commit code, tests and the report; push.
