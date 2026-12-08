# Dublin overnight 2026-12-08 → 09: strategy sweep, wallet scout, three shadows

_Status: IN PROGRESS. Started 2026-12-08 23:05 UTC on `ip-172-31-25-97` (right box: no `~/rd3-alt`). Brief: `briefs/brief-1208-overnight-dublin.md` on `claude/project-thread-zxae5w`._

## 0. First lines (updated as the night goes)
- **Shadows running:** none yet.
- **Deployable on Lighter now:** not yet assessed.
- **Top 3 for 12-14:** not yet assessed.
- **Operator, read this first: the recorders wrote nothing from 2026-12-05 evening to 2026-12-08 22:54 UTC, and the wallet census is still not writing.**
  - `~/shadow-rec` and `~/feeds-rec` hold full days 11-14..12-04 and part of 12-05; 12-06 and 12-07 are empty (zero-byte hour files); 12-08 starts at 22:54 UTC, when `updown-rec` and `feeds-rec` were restarted. The root disk is now 145 GB with 88 GB free (the box doc says 58 GB), so I take it the disk was full and was enlarged tonight.
  - `updown-act` (pid from 12-07 11:15) is connected and receives trades (`msgs=818k`) but logs `rows=0` every minute and has written no `act-*.bin` file on 12-08. Rule 3 forbids me to restart it. **Command for the operator: `sudo systemctl restart updown-act`, then check that `~/shadow-rec/$(date -u +%F)/act-*.bin` grows.**
  - Consequence tonight: the validation span 12-01..12-07 has data only for 12-01..12-05 (12-05 partial).

## 7. Disk, load, deviations, operator decisions
### Disk and load
- Start 2026-12-08 23:05 UTC: 88 GB free of 145 GB (40% used); RAM 3.8 GB, 2.4 GB available; load 0.21. `Linger=no`, so shadows will run in `tmux -L research`, session `shadows` (a reboot stops them).

### Deviations from the brief
- The brief file was not on the box at the start. Before it arrived (and before I had read its rules) I looked for it with a filename search and one `grep -i brief ~/.bash_history`, which returned no lines; no history content was shown or read. I also ran `git -C <repo>` commands with `~` as the working directory. Neither was repeated after reading rules 1 and 7.
- Worktree base: the local clone only tracks `origin/research/shadow-trades`, so `origin/research/dublin-1125` did not exist as a ref. I branched from commit `998ae82`, which `git ls-remote` confirms is the remote tip of `research/dublin-1125`.

### Operator decisions (questions I could not ask; conservative option taken)
1. **Restart `updown-act`?** Not done (rule 3). The census has a gap from 12-05 onward until someone restarts it.
