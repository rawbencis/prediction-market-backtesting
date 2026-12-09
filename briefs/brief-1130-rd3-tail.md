# Brief 2026-11-30: R-D3 registered read, then the exchange-triggered late tail (R3T, Dublin box)

You are Claude Code on the Dublin recorder box (eu-west-1). Paper research only. Read this whole brief, `docs/box-dublin.md` and `reports/dublin/2026-11-27-m2-tail.md` (branch `research/m2-tail`) before doing anything. Expected effort: 3–5 hours. Write the report as you go.

**Do not start before 2026-11-30 01:15 UTC.** Part 0 checks this without opening any result.

## Why
M2 (11-27) closed the idea that a TWAP-aware fair value picks cheap tails in the final minute. But that value used the Chainlink stream (0.2–0.9 s behind the exchanges) and a slow volatility. OhioAI's late tail buys, profitable lifetime (+38.5% without its 3 largest wins, mostly October), are bought inside a burst, a median 6¢ above the ask one second earlier. So its signal is whatever moves first. The open question: **does an exchange-triggered buy of the cheap side late in the window pay at Dublin latency?** R-D3 is that trigger, registered and blind since 11-15, and its read is now due.

Known limits (do not retest): the Tokyo live probe of R-D3 filled ~12% of attempts and lost −21.8¢/share where the simulation said 74% fills and +3.7¢ (`claude/rd3-live-tokyo.md`). The registered `dublin` scenario uses a 50 ms taker hold; the measured hold is ~150 ms. **No simulated number in this brief is a case for live trading.**

## Hard rules
- No orders, no signing, no keys. Never read `.env`, SSM, wallet files, `~/.bash_history`. No `sudo`, no `systemctl`.
- Don't touch running services, timers or sessions (`updown-rec`, `updown-act`, `feeds-rec`, `hourly-rec`, `rd3-eval`, the other evaluators, the `sports`, `pf1` and `m2` tmux sessions). Don't switch the branch of `~/dublin-retest/repo`. Never edit `~/dublin-retest/frozen/`.
- Memory: every job that reads recordings or result files runs as `systemd-run --user --scope -q -p MemoryMax=800M -p CPUQuota=80% nice -n 19 …`, one day at a time, one job at a time. Nothing heavy 00:12–01:10 UTC. If `free -m` shows < 800 MB available, wait or stop and say so. If a day fails under the cap, say so; do not raise the cap above 1200M.
- **Do not read:** `~/mom-res`, `~/breakout-res`, anything `rd45`, fav-hedge outputs; rows of wallet `0xc387c2a4` dated 11-24 or later; BTC 15m or Lighter data dated 11-28 or later (PF1's holdout); any up/down data dated 11-30 or later.
- `~/rd3-res` is read **once**, in Part 1, and only if Part 0 passes.
- Git: `git -C ~/overnight-wt worktree add ~/rd3-tail -b research/rd3-tail research/m2-tail`. Push that branch only; never `main`, never `--force`. Before every commit: `git diff --cached | grep -iE 'secret|private|0x[0-9a-f]{64}'` and stop on a match.
- Session: `tmux new -s rd3tail`, then `cd ~/overnight-wt && claude --settings ~/overnight-settings.json --permission-mode auto`. Don't rely on background timers.
- Write `frozen/R3T_plan.json` (Parts 2 and 3 exactly as below), commit and push it **before Part 1**.

## Part 0. Gate (file names and row counts only)
For each day 2026-11-15..11-29: does `~/rd3-res/rd3-DAY.csv` exist (name and `wc -l` only), and how many `pm-HH.bin` files does `~/shadow-rec/DAY/` hold? A day counts when the CSV exists and there are ≥ 23 hourly files. 11-24 is partial and will not count.
- **Fewer than 14 counted days: stop.** Write which day is missing and why. Do not open any CSV, do not run the aggregator (it prints results even when it says "not readable"). Never start `rd3-eval` yourself.
- 14 or more: go on.

## Part 1. The registered R-D3 read (once, as written)
```
CAP="systemd-run --user --scope -q -p MemoryMax=800M -p CPUQuota=80% nice -n 19"; PY=~/shadow-venv/bin/python
cd ~/rd3-tail && $CAP $PY dublin1125/rd3_read.py --res ~/rd3-res --from 2026-11-15 --to 2026-11-29
```
- Report its output verbatim: days counted, days not counted, fills, net and interval for dublin / tokyo / colo, verdict. Rule: `~/dublin-retest/frozen/R-D3.md`. An interim look at 11-15..17 happened on 11-18; say so beside the verdict.
- Descriptive lines beside it (they change nothing in the verdict): the same at the true fee (0.05·p(1−p) for matches from 2026-11-21 00:03 UTC; rescale `fee_c` by 5/7); a window-cluster bootstrap interval; the split 30–120 s / 120–300 s; mean paid − seen ask; 2 s markout.

## Part 2. Late-tail cut of the registered rows (descriptive; cells fixed here)
Rows `src = fut`, `scn = dublin`, from the same CSVs. R-D3 only fires with ≥ 30 s left and a seen ask of 10–90¢, so this part cannot see asks under 10¢ or the last 30 s.
- Cells: seconds left {30–60, 60–120} × seen ask {10–20, 20–30, 30–50, 50–70, 70–90}¢ = 10 cells. The **tail cells** are 30–60 s × {10–20, 20–30}¢.
- Per cell: attempts, fills, fill rate, mean paid − seen ask, net ¢/share at 0.07 and at the true fee, ROI per $ staked, 90% interval by window-cluster bootstrap, 2 s markout, days positive, both halves (11-15..21, 11-22..29), and the `tokyo` scenario beside it.

## Part 3. Realistic timing and the full tail (descriptive rerun from raw; new code, never the frozen copy)
Copy `~/dublin-retest/frozen/rd3-code/{rd3_eval.py,dsim.py}` into `~/rd3-tail/r3t/` and change only what is listed. Output to `~/r3t-out/`, never to `~/rd3-res`.
- Same signal (Binance USD-M, ≥ 2 bp within 500 ms, 2 s debounce), same decision and send timing (`dublin`).
- Domain widened: seconds left 5–120; seen ask 1–90¢ (book tick is 0.1¢ under 4¢: keep the seen price as is); limit = seen ask + 1¢.
- Taker hold ∈ {50 (control), 150, 250} ms. Pessimistic fill: ≥ 5 shares still at ≤ limit 100 ms after the match.
- Fee: the census fee by window (`reports/dublin/fees_by_window.csv`; 0.05 for windows after its last row).
- Days: every counted day from Part 0.
- **Control first:** with hold 50, the original domain and fee 0.07, the rerun must reproduce Part 1's `dublin` fills and net within 1%. If not, stop and find out why.
- Cells: seconds left {5–20, 20–40, 40–60, 60–120} × seen ask {1–5, 5–10, 10–20, 20–30}¢ = 16 tail cells, at each hold. Report 30–90¢ as one row per time bucket for context.
- Per cell and hold: attempts, fills, fill rate, pessimistic fill rate, mean paid − seen ask, net ¢/share, ROI per $, 90% interval by window-cluster bootstrap, SE floored at the binomial SE at the paid price, both halves, days positive, smallest edge detectable at 2.5 SE.
- Also, for the tail cells at hold 150: how often OhioAI bought the same token within ± 1 s of our simulated match (census), and net with / without it.

## Freeze rule (fixed now)
At most 2 tail cells, at hold 150: ≥ 100 fills; net ≥ +2¢/share with interval low > 0; net > 0 at hold 250 and under the pessimistic fill; positive in both halves. Write `frozen/R3T_pick.json` and push.
- **Holdout (registered, do not run now):** the first 14 fully recorded days from 2026-11-30, read once on or after 12-14, same code, hold 150. Pass: net ≥ +2¢/share, interval low > 0, ≥ 100 fills, > 0 at hold 250 and pessimistic. Print the command.
- A holdout pass would justify only a 5-share live probe from dublin 2, which is the operator's decision. Say so.
- If no cell qualifies: **closed**. Say which cells came closest and what they could and could not detect.

## Output
`reports/dublin/2026-11-30-rd3-tail.md` on `research/rd3-tail`: verdict first (R-D3: pass / kill / neither; late tail: closed / frozen pick), Part 0 table, Part 1 verbatim with the descriptive lines, Part 2 table, Part 3 control and tables, the frozen pick or the closing statement, deviations from this brief. Commit code, frozen files and report; push the branch.
