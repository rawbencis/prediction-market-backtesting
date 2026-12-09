# Tokyo brief (draft 2026-12-09): Lighter perps, LP1: a measurement built to rule the perp ideas out

You are Claude Code on the Tokyo research box (ap-northeast-1). Paper research only. Read this whole brief first. Budget: 3 hours of work spread over a 48-hour recording. Written on the Dublin box by the overnight session of 12-08 (`reports/dublin/2026-12-08-overnight.md` §2); **not run**.

**Question.** Is there any taker or maker edge on Lighter BTC/ETH perpetuals for an account at our speed? Expected answer: no. Three Polymarket families map to perps and none can be judged from Dublin: the lead-lag taker (Binance moves first), order-flow following, and quoting with a fast pull. All three depend on one number: how long a Lighter perp quote stays stale after Binance moves, against the taker hold (300 ms standard account, 140 ms premium) and 0 ms maker cancels (docs.lighter.xyz, fetched 12-08).

## Hard rules
1. No orders, no signing, no accounts. Never read `.env`, SSM parameters, wallet files, `~/.bash_history`. No `sudo`, no `systemctl`.
2. This box runs live money: never start, stop, restart or edit anything listed in rule 2 of `brief-1203-lighter-rd3.md`.
3. Session `tmux -L research new -s lp1`. Never run git or python from `~`.
4. One heavy job at a time, in `systemd-run --user --scope -q -p MemoryMax=1500M -p CPUQuota=60% nice -n 19 …`. Check `free -m`, `uptime`, `df -h ~` first.
5. Disk: report free space at the start. The recorder may write at most 1 GB in total; if free space is under 22 GB, do Part 0 only.
6. Public data only: Lighter public websocket and REST, Binance USD-M public stream. ≤ 2 requests/s per host.
7. Freeze `frozen/LP1_plan.json` (Parts 1–2 below) and push it before computing any number.
8. Git: new worktree and branch `research/lighter-perp-lp1` from `research/lighter-rd3`. Push that branch only.

## What is already known
- **The signal has no value on its own.** Dublin D2P, 16 days: after a Binance USD-M move of ≥ 4 / 8 / 16 bp in 500 ms, entering one second later earns +0.1 to +0.5 bp gross over 5 s to 5 min on Binance's own price (0 of 24 cells; best BTC 8 bp, 5 s: +0.49 bp [+0.20, +0.77]). So a perp edge can only be a stale Lighter quote, not a forecast.
- **Fees.** Standard: 0 maker / 0 taker, 300 ms taker and cancel latency. Premium: taker 2.8 bp, maker 0.4 bp, taker latency 140 ms, cancels and post-only immediate.
- **Funding carry is closed** (Dublin D3F, 0 of 24 cells).
- **On the binaries the same structure lost:** LR3 upper bound −3.89¢ with no latency; premium makers cancel in 0 ms.

## Part 0 (15 min, no new code)
From `reports/tokyo/2026-12-03-lighter-rd3.md` and the L1-D section of `2026-11-27-pascal-lighter.md`: quote how fast Lighter binary quotes move after a Binance move. One paragraph on what that implies for perps, whose makers are larger and faster.

## Part 1. Record 48 hours
BTC and ETH perps (market ids 1 and 0): top 5 levels on every change and all trades with account ids, from Lighter's public websocket; Binance USD-M aggTrades for BTCUSDT and ETHUSDT. Receive time in µs. Disk guard, daily files, reconnect with backoff. Run in `tmux -L research`, session `lp1`.

## Part 2. One table, then the kill ladder
For every Binance move ≥ M in 500 ms (M = 4, 8, 16 bp; debounce 2 s), in exchange time:
- Share of moves after which Lighter's best quote on the taker's side is still at its pre-move price at +50, +140, +300, +500 ms. Time to the first reprice (p10 / p50 / p90).
- Value of a taker entry at the Lighter quote shown at +140 ms and at +300 ms, marked to the Binance mid 5 s and 60 s later, in bp, minus the fee of that account type and half the Lighter spread at exit. 90% CI by hour-block bootstrap.
- Spread and top-of-book size at the signal.

**Kill ladder (stop at the first that applies):**
1. **K1.** Under 20% of quotes survive to +140 ms. Everything taker-side is closed; write it up.
2. **K2.** The +140 ms premium entry nets below +1 bp with the lower bound under 0, and the +300 ms standard entry too.
3. Only if something survives: the maker view (markout of resting quotes at 1 s and 5 s by account id, top three makers) and a frozen pick for a 14-day forward holdout. No live step without the operator.

## Output
`reports/tokyo/<date>-lighter-perp-lp1.md`: verdict in the first line (closed at K1 / K2 / pick frozen, with the number), the table, disk at start and end, deviations. Commit code, tests, frozen plan, report; push the branch.
