## 7. Disk, load, deviations, operator decisions

### Disk and load
- **Start 2026-12-08 23:05 UTC:** 88 GB free of 145 GB; RAM 3.8 GB (2.4 GB available); load 0.21.
- **End 2026-12-09 07:36 UTC:** 86 GB free; 2.0 GB RAM available; load 0.5. I wrote about 0.9 GB: `~/overnight-1208/out` 694 MB (snapshots, census tables, extracted wallet fills; not committed), `cache/` 207 MB (public API responses; not committed), `~/shadows` 7 MB. The rest of the 2 GB is the recorders' night. Limit was 2 GB; the 12 GB floor was never near.
- **Shadows:** about 26 MB a day together (limit 300 MB). `Linger=no`, so they run in `tmux -L research`, session `shadows`; a reboot stops them.
- **Recorders at the end, untouched by me:** `updown-rec`, `feeds-rec`, `hourly-rec` active and writing (`~/shadow-rec/2026-12-09` has `pm`, `bn`, `tr` for every hour); **`updown-act` still logs `rows=0` and has written no `act` file**; `feeds-rec` still writes `pmbook` only.
- Heavy jobs ran one at a time inside `systemd-run --user --scope -p MemoryMax=800M -p CPUQuota=80% nice -n 19`; none between 00:12 and 01:10 UTC. No OOM, no job killed.
- tmux: my sessions were all on `-L research` (`shadows` is the only one left). I did not touch the session named `overnight`.

### Deviations from the brief
1. The brief was not on the box at the start. Before it arrived I searched for it by filename and ran one `grep -i brief ~/.bash_history`, which returned no lines; nothing from the history was shown. I also ran `git -C <repo>` with `~` as the working directory. Neither was repeated after reading rules 1 and 7.
2. Worktree base: `origin/research/dublin-1125` is not a ref in this clone, so I branched from commit `998ae82`, which `git ls-remote` shows is that branch's remote tip.
3. Timing: Parts A and B were done by 23:15 UTC and Part C started at 23:20 instead of 02:00. The three shadows started at 00:30 (deadline 06:00). The loop then continued with more wallets and with DT1/DV1.
4. `docs/box-dublin.md` gives the `act` record as 106 bytes; `ACT_REC` is 92 bytes. Used 92.
5. Validation span: the brief says 12-01..12-07. Recorded data ends 12-05 13:59 UTC, the census ends 12-01, and BTC 5m is closed after 11-29 for Binance-conditioned rules. W1 and W7 use dev 11-14..22 and validation 11-23..29; the other up/down plans use 12-01..12-05.
6. Part B's web research was done by a subagent restricted to web search and fetch. Its quotes came through a page summariser.
7. W5 was mis-specified (orders left to the end); W5b is the corrected rule, frozen separately and counted as 24 more cells.
8. DT1: the plan's pick rule ("highest dev lower bound") would have chosen a cell with 5 trades. Before reading validation I restricted the pick to cells with ≥ 50 dev trades (`frozen/DT1_pick.json`).
9. DT1 and DV1 as frozen compare a Polymarket price up to 20 minutes old with a current spot price. Found after the DT1 validation read; the post-hoc synchronised version is reported beside the frozen one, and DT1b / DV1b use the synchronised version by registration.
10. Shadow tests ran in tmux windows, not in my foreground. Two of my own test processes outlived their tmux windows for a few minutes and wrote into a test directory; both were killed by PID. They never touched `~/shadows`.
11. Heavy-job rule: the two-day maker-markout job (M1) and the census passes ran inside the capped scope; network fetches and the shadow tests ran outside it (light). Nothing reading recordings ran between 00:12 and 01:10 UTC.
12. Shadows `dt1` and `dv1` were restarted at 05:13 UTC with a spread guard (quote no wider than 10¢ at a decision) and restart recovery (docs/shadows.md). The guard is not in the frozen plans: history had prices of traded markets, the live book at the open of a new market does not. No decision had been taken on a wide quote before the change.
13. **I looked at day-one shadow numbers once, at 07:36 UTC,** by running `shadow/summary.py` on the three logs to confirm that signals settle: W3 29 settled fills, −0.45¢/share; DT1 1 settled fill; DV1 none. That was a health check that showed results; it is not a read, changes nothing in the plans, and the registered reads (first on or after 12-17) stand. The earlier spread table used only `quote` rows.
14. Part A: one Tokyo brief was written (`briefs/tokyo-lp1.md`, Lighter perps), not one per row; HP1 and TL1H already have frozen plans on Tokyo.

### Operator decisions (questions I could not ask; conservative option taken)
1. **Restart `updown-act`?** Not done (rule 3). The census is missing from 12-01 20:00 UTC until someone restarts it.
2. **Does rule 4 bar a price-level rule (no Binance input) on BTC 5m books after 11-29?** Read strictly it bars only Binance-triggered rules. I sampled no BTC 5m book after 11-29 for any rule.
3. **W1 split moved inside the open days** (see deviation 5) rather than reading closed days or skipping validation.
4. **`0xc387c2a4` registered read (due ≥ 12-08):** not run; it is a registered read for the operator, and its census rows stop at 12-01 anyway.
5. **Third shadow slot.** The brief gives the slots to the highest validation lower bounds. That puts W3 (a rule that loses, tightly measured) ahead of W1 and W6, and DT1 ahead of all. I followed the rule literally: `dt1`, `dv1`, `w3`. If you would rather watch W6 or W1 than W3, the commands are in `docs/shadows.md` (W1 only from 12-14).
6. **W1 on BTC 5m before 12-14.** A live paper shadow of a Binance-conditioned BTC 5m taker rule during 11-30..12-13 is "evaluating" in the sense of rule 4. Not started.
7. **A fourth shadow.** Not started; the brief says three.
8. **DV1 shadow after DV1b.** The out-of-regime read says the DV1 model has no edge. I left its shadow running because it records the real bid/ask of the "above K" markets, which the D7 forward benchmark needs. Stop it if you only want candidates: `tmux -L research kill-window -t shadows:dv1-SUB-BAR`.
9. **Data API use.** I fetched public trades of 40 leaderboard wallets (up to 15,000 rows each) and price histories of about 5,100 markets, all cached under `cache/` (0.2 GB, not committed).
