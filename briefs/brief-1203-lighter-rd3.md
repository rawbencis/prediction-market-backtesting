# Tokyo brief 2026-12-03: R-D3 on Lighter (LR3), a test built to rule it out

You are Claude Code on the Tokyo research box (ap-northeast-1). Paper research only. Read this whole brief before doing anything. Write the report as you go. Budget: 3 hours.

**Question.** Does the R-D3 rule (a Binance move triggers a taker buy of the favoured side) make money on Lighter BTC 15m up/down from this box? The expected answer is no. The job is to show it with the fewest steps, and to stop at the first kill.

## Hard rules
1. **No orders, no signing, no accounts.** Never read `.env`, SSM parameters, wallet files or `~/.bash_history`. No `sudo`, no `systemctl`.
2. **This box runs live money.** Never start, stop, restart or edit: Octopus, `/home/polymaker`, poly-maker, superscalper, polyparrot, agent-zero, `lp-arb-paper`, `lp-arb-shadow.timer`, `onetouch-shadow`, `updown-rec`, the 15m and 1h Lighter recorders (`tl1:rec1h`, `~/trend-ladder`), **`hp1-probe` (live since 12-02: `~/hp1-probe-live`, `~/hp1-probe`)**, `~/lp-arb/code`, `~/lp-arb/probe-code`, `~/rd3-repo`. Reading code for reuse is fine.
3. Session: `tmux -L research new -s lr3`, then `claude --settings ~/overnight-settings.json --permission-mode auto`. Never run git or python from `~`.
4. One heavy job at a time: `systemd-run --user --scope -q -p MemoryMax=1500M -p CPUQuota=60% nice -n 19 …`. Check `free -m`, `uptime`, `df -h ~` first. Stream one hour file at a time.
5. **Disk is short on this box.** Report free space at the start. Write under 300 MB in total. If free space is below 22 GB, do Part 0 only and say so.
6. **Closed data.** Lighter and Polymarket up/down data from 2026-11-28 on stays closed. Do not read `~/rd3-res`, `~/mom-res`, `~/breakout-res`, anything named `rd45`.
7. Network: Binance public data only if Part 1 needs it (see Data), ≤ 1 request/s.
8. **Freeze before reading.** `frozen/LR3_plan.json` (everything in Parts 1 to 3) is committed and pushed before any dev number is computed. A holdout is read once.
9. Git: new worktree `~/lighter-rd3`, new branch `research/lighter-rd3` from `research/lighter-late-fav` (reuse `tl1/sim.py`, `records.py`, `analyze.py` by import or copy). Push that branch only; never `main`, never `--force`. Before every commit grep the staged diff for `secret|private|0x[0-9a-f]{64}` and inspect any `key` hit.
10. Never rely on a background timer to resume you.

## Why
- **R-D3 on Polymarket BTC 5m, Dublin.** Paper, 15.8 days, 7,583 signals: 59.0% wins, +6.15¢/share at the signal ask. The quote is still hittable for 91% of signals at +100 ms, 74% at +250 ms, 51% at +500 ms, 29% at +1 s, and the survivors are worth the same (+5.8¢ at +1 s). Live since 12-03 10:31 UTC: 56% of FAKs fill at the seen ask, send to ack about 1 s. The edge, if real, is that Polymarket quotes stay stale for hundreds of ms after a Binance move.
- **Lighter is built the other way round.** Engine in AWS Tokyo, 2 ms from this box, beside Binance. Maker cancels land in 0 ms (premium) while taker orders are held: our IOCs matched 153 / 161 / 167 ms after send (p10 / p50 / p90). A maker that watches Binance pulls before we match.
- **Costs.** Fee 0.01·p(1−p) (0.25¢ at 50¢, a fifth of Polymarket's), but the median spread is 4¢ and there is no 5m market, so a 2 bp move shifts the price less.
- **Not yet tested.** The stale-quote taker (S5) used the Polymarket mid, not Binance. L1 was a maker. L1-D measured how fast Lighter quotes move after a Binance move: start there.

## Data
- `~/lighter-data`: BTC 15m books (top 3 levels), trades with both account ids, outcomes. **Dev 2026-11-11..11-20.** 11-21..11-27 is the conditional holdout (Part 3).
- Binance: the series L1 used, from `~/shadow-rec` and `~/archive/shadow-rec/*.tar.zst`. Say whether it is spot or USD-M futures and its time resolution. R-D3 triggers on USD-M BTCUSDT trades. If only spot exists, use it and say so in the verdict line. Download USD-M `aggTrades` from Binance's public data only if free disk is above 30 GB; process one day, delete it.
- View lags at this box: Lighter + 2 ms, Binance + 4 ms. Join in exchange time.

## Part 0. What is already known (15 min, no new code)
Read the L1-D section of `reports/tokyo/2026-11-27-pascal-lighter.md` on `research/pascal-lighter`. Quote: time until Lighter's best quotes change after a Binance move ≥ 2 bp / 250 ms (p10 / p50 / p90), whether maker 712772 reprices in under 50 ms, and the markout of taker trades made within 500 ms of a move. One paragraph: what this already implies for a taker matching 160 ms after the move.

## Part 1. Signal and persistence (dev, descriptive)
**Signal, as in `rd3_live.py`** (`~/rd3-repo/research/rd3_live/`, read only): on each Binance trade at time t, ret = 1e4·ln(P_t / P_ref), P_ref = the last trade price at or before t − W, no older than 1,500 ms before that. Signal when |ret| ≥ M. Debounce 2 s. Favoured side: Up if ret > 0, Down if ret < 0. Primary M = 2 bp, W = 500 ms.

For every signal with 30 to 900 s left in the Lighter BTC 15m window and the favoured side's ask in [10, 90]¢ with ≥ 5 shares (Up: the ask; Down: 1 − bid):
- Is the favoured side still offered at ≤ the seen price with ≥ 5 shares at +50, +100, +160, +300, +500, +1,000 ms after the signal is seen here? Share of signals at each delay, and time to the first reprice (p10 / p50 / p90). Split by which maker was on top (712772, 763239, other).
- Signals per day, spread at the signal (≤ 2¢, 3 to 4¢, > 4¢), time left ([900, 300), [300, 120), [120, 30)).
- The table beside the Polymarket figures in "Why".

## Part 2. Replay (dev) and the kill ladder
**Order.** IOC buy of the favoured side, 5 shares (30 beside), limit = seen price + 1¢, sent 1 ms after the signal is seen, matched D after send against the recorded top 3 at that moment. D = 160 ms primary, 300 ms beside. Hold to settlement on Lighter's outcome. Fee 0.01·p(1−p) on the price paid. At most 2 entries per window (no cap beside).

**Fills.** Plain: displayed size at the match. **Pessimistic (the one that counts):** the quote must still show the size 100 ms after the match, and the fill is dropped if a recorded taker trade took that price between our send and our match.

**Primary cell (the port, named in advance):** M 2 bp, W 500 ms, 30 to 300 s left, any spread, D 160, pessimistic.

**Grid (36 cells, selectable only if the ladder gets that far):** M ∈ {2, 4, 8} bp × W ∈ {250, 500} ms × time left ∈ {[900, 300), [300, 120), [120, 30)} × spread ∈ {any, ≤ 2¢}.

**Controls.**
- Upper bound: the primary cell at D = 0, plain fill. No latency, no competition.
- No signal: the same side and time-left mix bought at random moments with no Binance move in the last 2 s. It should net about −(half-spread + fee).

**Kill ladder. Stop at the first that applies and write LR3 up as closed.**
1. **K1.** The upper bound nets below +1.0¢/share on dev. Run nothing else.
2. **K2.** The primary cell nets below +1.0¢/share or has fewer than 150 pessimistic fills, **and** no grid cell with ≥ 150 pessimistic fills nets ≥ +1.0¢/share.

**Validation before reading dev.**
- V1: a synthetic book that follows Binance with no lag: every cell nets −(half-spread + fee) within 0.2¢.
- V2: planted quotes that lag Binance by 400 ms: positive at D = 160, gone at D = 500.
- V3: recorded taker trades within 500 ms after a primary signal, on the favoured side: their ¢/share to settlement, beside Part 0's markout.

**Per cell:** signals/day, fill rate (plain, pessimistic), net ¢/share with a 90% CI (bootstrap by window), win rate against mean price paid, $/day at 5 and 30 shares, days positive, share of fills where a real taker hit first. Count the cells looked at and how many would clear +1.0¢ by chance.

## Part 3. Only if something survives K2
- Pick the cell with the highest dev 90% lower bound among cells with ≥ 150 pessimistic fills. Write `frozen/LR3_pick.json`, commit, push.
- Read 2026-11-21..11-27 once. Say in the report that L1 used these days once for a maker rule and that their trades appear in pooled tables.
- **Pass:** net ≥ +1.0¢/share (pessimistic, D = 160), lower bound > 0, ≥ 100 fills, ≥ 5 of 7 days positive.
- A pass registers a forward holdout on the first 14 full recorded days from 2026-12-05 (print the command and the date). It leads to a minimum-size live probe with operator approval, not to a strategy.

## Output
`reports/tokyo/2026-12-03-lighter-rd3.md` on `research/lighter-rd3`: **the verdict in the first line** (closed at K1 / closed at K2 / pick frozen, with the number that decides it and which Binance series was used), Part 0 paragraph, the persistence table beside Polymarket's, validation, the primary cell and controls, the grid only if reached, the frozen files, disk free at start and end, deviations from this brief. Commit code, tests, frozen files and report; push the branch.
