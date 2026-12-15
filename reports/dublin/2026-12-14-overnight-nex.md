# Dublin overnight 2026-12-14 → 15: how NEX works, how participants react, where a niche could be

Status: IN PROGRESS (written as the night goes; the first-lines summary is filled in last).
Box `ip-172-31-25-97`, worktree `~/overnight-1214`, branch `research/overnight-1214`. Paper research, public data only.

## 0. First lines

_(filled in at the end)_

## 7. Housekeeping (kept current)

- **Start:** 2026-12-15 00:07 UTC. Disk 71 GB free of 145 GB; RAM 3.8 GB, 1.0 GB in swap; load 0.33.
- **Wrong-box check:** hostname `ip-172-31-25-97`, no `~/rd3-alt`. Correct box.
- **Days read:** see each part.

### Deviations from the brief
1. **Part 0 winners.** The frozen evaluator reads settlement winners from `~/dublin-retest/winners.csv`, which stops at
   2026-12-04 00:00 UTC (the nightly filler evidently stopped). I did not write to that file. Winners for the missing BTC 5m
   windows were fetched from Gamma (same source and parsing as `dsim.fetch_winners`) into `cache/winners.csv` and passed
   to the frozen `rd3_eval.run(day, winners=...)` through its existing argument. Rule, code and parameters unchanged.
2. **Part 0 days.** `r3t/holdout.sh` wants 14 fully recorded days from 11-30 and would walk into NEX days (12-14 has 24
   hour files). Per the brief ("legacy data only", "do not extend the window") the read uses the 10 fully recorded days
   inside 11-30..12-13: 11-30, 12-01..04, 12-09..13. The script itself is not run; its two inner commands are.
3. **A2 live test** started at 00:15 UTC, inside the 00:12–01:10 quiet period: four small processes (≤ 150 MB each, a few
   % CPU when the market is quiet). Judged light; everything capped at 700 MB waited until 01:10.

### Operator decisions
- _(collected below as they arise)_
