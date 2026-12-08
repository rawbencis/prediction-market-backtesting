## 7. Disk, load, deviations, operator decisions

### Disk and load
- Start 2026-12-08 23:05 UTC: 88 GB free of 145 GB; RAM 3.8 GB (2.4 GB available); load 0.21. `Linger=no`, so shadows will run in `tmux -L research`, session `shadows` (a reboot stops them).
- Heavy jobs ran one at a time inside `systemd-run --user --scope -p MemoryMax=800M -p CPUQuota=80% nice -n 19`.

### Deviations from the brief
1. The brief was not on the box at the start. Before it arrived I searched for it by filename and ran one `grep -i brief ~/.bash_history`, which returned no lines; nothing from the history was shown. I also ran `git -C <repo>` with `~` as the working directory. Neither was repeated after reading rules 1 and 7.
2. Worktree base: `origin/research/dublin-1125` is not a ref in this clone, so I branched from commit `998ae82`, which `git ls-remote` shows is that branch's remote tip.
3. Part C started at 23:20 UTC instead of 02:00, because Parts A and B finished early.
4. `docs/box-dublin.md` gives the `act` record as 106 bytes; `ACT_REC` is 92 bytes. Used 92.
5. Validation span: the brief says 12-01..12-07. Recorded data ends 12-05 13:59 UTC, and BTC 5m is closed after 11-29 for Binance-conditioned rules. W1 uses dev 11-14..22 and validation 11-23..29; the other plans use 12-01..12-05.
6. Part B web research was done by a subagent restricted to web search and fetch.

### Operator decisions (questions I could not ask; conservative option taken)
1. **Restart `updown-act`?** Not done (rule 3). The census is missing from 12-01 20:00 UTC until someone restarts it.
2. **Does rule 4 bar a price-level rule (no Binance input) on BTC 5m books after 11-29?** Read strictly it bars only Binance-triggered rules. I sampled no BTC 5m book after 11-29 for any rule.
3. **W1 split moved inside the open days** (see deviation 5) rather than reading closed days or skipping validation.
4. **`0xc387c2a4` registered read (due ≥ 12-08):** not run; it is a registered read for the operator, and its census rows stop at 12-01 anyway.
