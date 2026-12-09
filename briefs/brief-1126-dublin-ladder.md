# Dublin brief 2026-11-26: favourite ladder with take-profit (LT1)

You are a research session on the Dublin recorder box. Paper research only. Read this whole brief before doing anything.

## Hard rules
- No orders, no signing. Never load private keys, API secrets or signers. Do not read `.env`, SSM parameters, wallet files or credentials. `~/.bash_history` holds an exposed key: do not read it.
- No `sudo`, no `systemctl`. Do not touch running services: `updown-rec`, `updown-act`, `feeds-rec`, `hourly-rec`, the `sports` tmux session, anything under `/home/polymaker`, poly-maker-live, Octopus.
- Memory: this box also runs another memory-heavy job. Run everything with `nice -n 15`, process one day at a time, keep RSS under 1.5 GB. Check `free -m` before each run; if available memory is under 800 MB, wait or stop and write that in the report.
- Do not read registered results or data reserved for registered reads: R-D1..R-D5 outputs, fav-hedge A, and anything about wallet `0xc387c2a4` dated 11-24 or later.
- Git: work on a new branch `research/ladder-tp` in `~/dublin-retest` (or the clone the box notes name). Push that branch only: never `main`, never `--force`, never delete branches. Before every commit run `git diff --cached | grep -iE 'key|secret|private|0x[0-9a-f]{64}'` and stop if anything matches.
- Don't rely on background timers or `sleep` loops surviving: do the work in the foreground, commit as you go.

## Read first
`docs/box-dublin.md` and `docs/research-index.md` on `research/dublin-1125`; the simulator from the speed retest (`dsim_strict.py`, the `live` scenario, queue models `pess` / `prop`); `reports/dublin/fees_by_window.csv` (census fees).

## The idea (operator's)
1. At the start of each window a model picks the side expected to win (candle streak, momentum, moving averages).
2. Rest a ladder of maker buys on that side at preset steps.
3. Each filled rung gets its own maker take-profit sell x cents above its fill.

## What past evidence says (design constraints, not things to retest)
- **The opening book already prices streaks and momentum.** Candle count (48,926 windows) and the BTC overlay found no information beyond the mid; P(same outcome as previous) = 0.485. So the side model cannot be assumed to add edge: it is tested against its mirror (opposite side) and a seeded random side.
- **A take-profit cannot change expected value on a price that is close to a martingale.** EV per rung ≈ (mid shortly after the fill − fill price) + spread captured by the exit. A tight TP gives a high hit rate and rare large losses. Report EV and the loss tail, never the hit rate alone.
- **Resting buys are adversely selected:** −1.1 to −1.4¢ at 1 s joining the best bid; −2.4 → −3.0¢ seven ticks below. Rungs posted early and left resting do best (`0x239e726f` DEEP −0.65¢ at 1 s); orders re-posted after a move do worst.
- **Pulling on a Binance move helps:** the alt-pull lifted join-mode markout to +0.42¢ under `pess` (F3 join-maker). Toxic fills come with Binance moves; noise fills come without them. This is the only lever with prior evidence of turning markout positive.
- **The final minute is informed flow** (busiest second is 60 s left, 87–95% of taker $ buying the favourite).

So the ladder is adjusted to: post once at window open, never re-post, pull unfilled rungs on a Binance move against the side, cancel everything unfilled at 60 s left.

## Data and splits
- BTC 5m and BTC 15m from the Dublin recordings (books, trades, Binance).
- **Dev:** 2026-11-14..11-23. **Holdout:** 2026-11-25..12-01 (do not open any holdout day until the dev pick is frozen and pushed). 11-24 is excluded (recorder gap).
- Fees: makers pay 0. Taker exits (variant E2 only) pay the census fee for that window: 0.07·p(1−p) before 2026-11-21 00:03 UTC, 0.05·p(1−p) after. No rebates (ended at our size).

## Frozen design: write `frozen/LT1_plan.json`, commit and push it before any dev run

**Side models** (each computed only from data available before window open; each also run on its mirror side):
- `R`: seeded random side (control).
- `S1`: follow the previous window's outcome. `S2`: follow only after 2 same outcomes in a row (else skip the window).
- `M15`: sign of the BTC return over the previous 15 min. `M60`: previous 60 min.
- `EMA`: sign of (last 1m close − EMA 20 of 1m closes).
- `BOTH`: ladder on both tokens at once (pair control).

**Ladder** (one post at window open, anchor = chosen side's best bid at +1 s; `live` scenario post latency):
- step ∈ {1, 2, 3}¢; rungs K ∈ {1, 3, 5}; first rung at anchor or anchor − 1¢. 5 shares per rung.
- Skip rungs below 20¢.
- **Pull** ∈ {none, Binance ≥ 2 bp against the side within 250 ms, ≥ 4 bp within 500 ms}: cancel all unfilled rungs (cancel lands +90 ms; fills before it lands count). No re-post.
- Cancel all unfilled rungs at 60 s left.

**Take-profit:** on each fill, post a maker sell at fill + x, x ∈ {1, 2, 3, 5}¢ (post latency per `live`, queue per the fill model, capped at 99¢).

**Stuck inventory:** E1 hold to settlement; E2 taker sell at 30 s left (census fee + spread).

**Fills:** `live` scenario, strict fills capped at print size. Primary queue model `pess`; report `prop` beside it. Never report `front` as a result.

Grid: 2 markets × 3 steps × 3 K × 2 offsets × 4 TP × 3 pulls × 2 exits = 864 ladder configs. Simulate each config on both tokens once and store per-rung records (window, side, rung, fill time/price, markouts at 1 s/5 s/30 s, exit type, P&L). Side models are filters over those records, so models do not multiply simulation time.

## Validation before reading any dev result
- **V1:** synthetic martingale book → every TP's EV within 0.1¢ of the fill markout, with high TP hit rates (shows the TP doesn't create EV).
- **V2:** planted mean reversion after drops → ladder positive.
- **V3:** with pulls off and K = 1, offset 0, the rung's 1 s markout on dev matches the earlier join-mode numbers (−1.1 to −1.4¢ under `pess`) within noise. If not, find out why before going on.

## Dev
- Per (model, config, market): fills/day, ¢/share net per filled rung, $/day at 5 shares/rung, TP hit rate, mean loss on non-TP rungs, markouts, worst window, worst day; 90% CI by window bootstrap.
- Model value: for each config, model side minus mirror side (¢/share, CI).
- Mechanism table: markout at 1 s/5 s/30 s by pull setting and rung depth.
- **Stop early** if no cell has dev 30 s markout + 0.5¢ (exit spread capture) above 0 under `pess`: write it up as closed and skip the holdout.
- Dev pick: highest dev 90% lower bound among cells with ≥ 30 fills/day under `pess`. Write `frozen/LT1_pick.json` (exact config, model, market, code commit) and push it before opening holdout data.

## Holdout (registered pass rule)
PASS only if the frozen pick on 11-25..12-01, under `pess`, has net ≥ +1.0¢/share per filled rung with 90% lower bound > 0, ≥ 200 filled rungs, and positive on ≥ 5 of 7 days. Report `prop` beside it. Report the whole grid's holdout distribution as context, not as a selection.

If 12-01 is not yet recorded when dev finishes, stop after freezing the pick and write the holdout command in the report.

## Output
`reports/dublin/2026-11-26-ladder-tp.md` on `research/ladder-tp`: verdict first, validation, mechanism table, top 10 dev cells with CIs, model-vs-mirror table, the frozen pick, holdout (or the command to run it), deviations from this brief. Commit code, frozen files and report; push the branch.
