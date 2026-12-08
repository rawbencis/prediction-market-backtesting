# Dublin overnight 2026-12-08 → 09: strategy sweep, wallet scout, three shadows

_Status: IN PROGRESS (last update 2026-12-08 23:45 UTC). Box `ip-172-31-25-97` (the recorder box; no `~/rd3-alt`). Brief: `briefs/brief-1208-overnight-dublin.md` on `claude/project-thread-zxae5w`. Built by `d/build_report.sh` from `reports/dublin/parts/` and `reports/dublin/tables/`._

## 1. First lines
- **Shadows running:** none yet (Part E starts after the wallet loop; with no rule at the bar so far, the slots will be `SUB-BAR`).
- **Deployable on Lighter now: nothing.** Binaries: every family is closed by an existing result (§2). Perps: the two ideas Dublin could test with public data both fail at dev. The Binance-burst signal has +0.1 to +0.5 bp of continuation after a 1 s entry delay against 2–10 bp of cost (D2P, 0 of 24 cells). Funding carry with one leg on Lighter earns 0.4–3.7% a year gross per leg at dev and is negative after rebalancing costs (D3F, 0 of 24 cells).
- **Top 3 for 12-14:** (1) R-D3 BTC 8 bp: keep the paper arm running through the cut-over, then a 5-share live test; (2) R-D3 BTC 4 bp, same procedure; (3) Lighter × Polymarket arb > 4¢ with the Polymarket leg re-measured. The engine switch is reported by news sites only; Polymarket's own pages confirm three small API changes for 12-14 and say nothing about the 150 ms taker delay (see `2026-12-08-nex-retest-list.md`).
- **Operator, read this first: the recorders wrote nothing from 2026-12-05 14:00 UTC to 2026-12-08 22:54 UTC, and the wallet census has been off since 2026-12-01 20:00 UTC and is still not writing.**
  - `~/shadow-rec` and `~/feeds-rec` hold 11-14..12-04 and 12-05 up to 13:59 UTC. 12-06 and 12-07 are empty. 12-08 starts at 22:54 UTC, when `updown-rec` and `feeds-rec` were restarted. The root disk is now 145 GB with 88 GB free (the box doc says 58 GB), so I take it the disk filled and was enlarged tonight.
  - `feeds-rec` has recorded only `pmbook` since 11-30 14:00 UTC: no `twap60`, no `chainlink`. H1 (1h/4h) needs `twap60` for settlement; check the retention drop-in's flags.
  - `updown-act`: last census file is 12-01 hour 19. The process (started 12-07 11:15) is connected and counts trades (`msgs=818k`) but logs `rows=0` every minute. Rule 3 forbids me to restart it. **Command: `sudo systemctl restart updown-act`, then check that `~/shadow-rec/$(date -u +%F)/act-*.bin` grows.**
  - The R3T holdout (11-30..12-13) loses about 3.4 of its 14 days to the gap.
