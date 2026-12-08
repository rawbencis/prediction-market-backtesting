# Tokyo brief 2026-12-01: late favourite, cheap side, and the hour-end pair on Lighter (LF1, CS1, HP1)

You are Claude Code on the Tokyo research box (ap-northeast-1). Paper research only. Read this whole brief before doing anything. Write the report as you go.

## Hard rules
1. **No orders, no signing, no accounts.** Never read `.env`, SSM parameters, wallet files or `~/.bash_history`. No `sudo`, no `systemctl`.
2. **This box runs live money.** Never start, stop, restart or edit: Octopus, `/home/polymaker`, poly-maker, superscalper, polyparrot, agent-zero, `lp-arb-paper`, `lp-arb-shadow.timer`, `onetouch-shadow`, `updown-rec`, the Lighter 15m recorder, the Pascal recorder, **the 1h recorder** (tmux `tl1:rec1h` or `lighter-1h-rec.service`). Do not switch the branch of `~/trend-ladder` or edit files in it: the 1h recorder runs from that worktree.
3. Session: `tmux -L research new -s lf1`, then `claude --settings ~/overnight-settings.json --permission-mode auto`. Never run git or python from `~`.
4. One heavy job at a time: `systemd-run --user --scope -q -p MemoryMax=1500M -p CPUQuota=60% nice -n 19 …`. Check `free -m`, `uptime`, `df -h ~` first. One hour file at a time.
5. **Closed data.** Lighter and Polymarket up/down data from 2026-11-28 on stays closed for analysis until the operator confirms PF1's holdout has been read. Do not compute any P&L on recorded 1h books (TL1H's data). Do not read `~/rd3-res`, `~/mom-res`, `~/breakout-res`, anything named `rd45`.
6. Network: Lighter public API and read-only socket, Binance public data, ≤ 1 REST request/s.
7. **Freeze before holdout.** Plans and picks go to `frozen/`, committed and pushed before the data they govern is opened. Holdouts are read once.
8. Git: new worktree `~/late-fav`, new branch `research/lighter-late-fav` from `research/lighter-trend-ladder` (reuse `tl1/sim.py`, `records.py`, `analyze.py`, `history_table.py` by import or copy). Push that branch only; never `main`, never `--force`. Before every commit grep the staged diff for `secret|private|0x[0-9a-f]{64}` and for `key` outside identifiers; inspect hits before committing.
9. Never rely on a background timer to resume you.

## Why (TL1 report, 2026-11-30)
- Buying favourites mid-window on Lighter 15m loses: at a tight ask (spread ≤ 2¢) every band from 50¢ to 95¢ nets −1.3 to −5.4¢/share. Favourites at 60–80¢ win 3–4 points less than their price.
- Real takers buying the favourite made money only at the end: +2.8¢/share [+0.7, +5.0] in the last 2 minutes on 15m, +9.8¢ [+7.0, +12.5] in the last 5 minutes on 1h. Those are chosen trades, not a rule.
- Live probe: Lighter IOCs matched 153 / 161 / 167 ms after send (p10 / p50 / p90), 85.5% filled. The simulator filled 97%, so simulated fills are optimistic.
- The 1h book is quoted at 2–3¢ but is about 10 shares deep.

## Part 0. Cheap side (CS1), one hour at most
If favourites are overpriced at a tight ask, the other side may be underpriced at its ask.
1. Extend the 10-second calibration (`calib_curve.py`, dev 11-11..11-20 only) to ask bands 5–50¢: band × spread gate × time left, per asset and pooled, window-clustered 90% CI. Report the pooled 20–40¢ band at spread ≤ 2¢.
2. As a rule: the first row in a window with ≥ 2 min left where a side's ask is in [20, 40]¢ and the spread ≤ 2¢; IOC buy at the ask, D = 160 ms (300 beside), 5 shares, hold to settlement; one per (window, side). Dev numbers with the pessimistic fill.
3. If the rule nets ≥ +1.0¢/share on dev with ≥ 150 fills: write `frozen/CS1_plan.json` (the rule as run, forward holdout below, pass = net ≥ +1.0¢/share, lower bound > 0, ≥ 150 fills, ≥ 9 of 14 days positive). Otherwise write it up as closed.

## Part A. Late favourite on 15m (LF1), existing recordings
**Data.** `~/lighter-data` books, trades and Chainlink 1 s (`lc`). **Dev 2026-11-11..11-20.** 11-21..11-27 is reported as a labelled second look only (its trades were already read in pooled tables). **Registered holdout: the first 14 full recorded days from 2026-12-05**, opened once, after PF1 is read and `frozen/LF1_pick.json` is pushed.

**Write `frozen/LF1_plan.json` and push it before any dev run.**
- **Fair value** at local time t: p = Φ(ln(S/K) / (σ·√τ)). S = the last Chainlink 1 s close received by t; K = the window's start price; τ = seconds left; σ = realised volatility per √second from the trailing {5, 30} minutes of Chainlink 1 s returns. A tie settles Up.
- **Trigger**, last 120 s of the window only: the first row where a side has p ≥ P and ask ≤ p − X. P ∈ {0.60, 0.80, 0.90}; X ∈ {2, 4, 6, 10}¢. One trigger per (window, side, P, X, σ).
- **Model-free control:** the first row in the last {120, 60, 30} s where a side's ask ≥ {70, 80, 90}¢, bought with no fair value.
- **Entry:** IOC buy at the ask seen, D = 160 ms primary (300 beside), 5 shares (30 beside), filled against the recorded top 3 at match time. Hold to settlement. Fee 0.01·p(1−p).
- **Primary fill model is pessimistic:** the quote must still show the size 100 ms after the match, and the fill is dropped when a recorded taker trade took that ask between our send and our match. Report the plain fill beside it.
- Reported by seconds left at the trigger: [120, 60), [60, 30), [30, 10), [10, 0).

**Validation before reading dev**
- V1: synthetic book that tracks fair value with no lag → every cell nets −(half-spread + fee) within 0.2¢.
- V2: planted quotes that lag fair value by 2 s → positive at D = 160; gone when D exceeds the lag.
- V3: real takers' favourite buys in the last 2 minutes on the dev days, from the recorded trades, beside the report's +2.8¢.

**Dev read.** Per cell: triggers/day, fill rate (plain and pessimistic), net ¢/share with 90% CI (bootstrap by window, BTC and ETH of a window together), $/day at 5 and 30 shares, days positive, share of triggers where a real taker hit first, share of those takers in the top 3 accounts. Count the cells and the number expected to clear the bar by chance.
- **Stop early:** no cell with ≥ 100 pessimistic dev fills nets ≥ +1.5¢/share at D = 160 → closed.
- **Pick:** highest dev 90% lower bound among cells with ≥ 100 pessimistic fills → `frozen/LF1_pick.json`, pushed.
- **Holdout PASS (registered):** net ≥ +1.5¢/share (pessimistic, D = 160), lower bound > 0, ≥ 100 fills, positive on ≥ 9 of 14 days. Print the command and the date. A pass leads to a minimum-size live probe with operator approval, not to a strategy.

## Part B. Hour-end pair (HP1): 1h against the last 15m window
**Structure.** The 1h window [T, T+60) and the 15m window [T+45, T+60) settle on the same Chainlink price S at T+60. Strikes: K1 = price at T (1h), K2 = price at T+45 (15m). Call the contract with the lower strike `lo` and the other `hi`. **Up on `lo` plus Down on `hi` pays at least $1 in every outcome, and $2 when S ends between the strikes.** Fair value = 1 + P(between). The opposite pair (Down on `lo`, Up on `hi`) pays $1 except between the strikes, where it pays 0.

**Tonight (no closed data needed)**
1. **Identity check on history.** For every hour from 2026-10-27 to 11-27 with both outcomes: strikes and end prices from Chainlink candles or the settlement rows; confirm the two markets used the same end price and that Up(`lo`) + Down(`hi`) paid ≥ 1 every time. Any exception: stop and report it (it means the settlement instants differ).
2. **Descriptive, 11-11..11-27:** every 1h trade in the last 15 minutes of its hour against the recorded 15m book at the same instant. Count the trades where buying the 1h side at the print and the matching 15m side at its ask cost less than $1 after fees; show cents under $1, shares, minutes left. Also the gap between the print and the fair 1h price implied by the 15m mid plus the model's P(between). This selects nothing.
3. **Replay code** `pair.py` on two books with synthetic checks: consistent books → no trigger under $1; a 1h quote lagging by 3 s → profitable triggers; the pair pays ≥ $1 on 100% of simulated paths.
4. **Write `frozen/HP1_plan.json` and push it:**
   - Window: the last 15 minutes of each hour, BTC and ETH. Strikes as each market records them.
   - **HP1-hard:** trigger when ask(Up, `lo`) + ask(Down, `hi`) + fees ≤ 1 − X, X ∈ {0, 1, 2}¢, both sizes ≥ 5.
   - **HP1-soft:** trigger when that cost ≤ 1 + P(between) − X, X ∈ {3, 5, 8}¢, P(between) from Part A's model.
   - Both IOCs are sent together; each matches at D = 160 ms (300 beside) on its own book, pessimistic fill as in Part A, size = the smaller displayed size capped at 30. A leg that fills alone is held to settlement and its P&L is included in the net.
   - **Hedge view (descriptive):** for each 15m favourite position LF1 would open in an hour's last window, the 1h side that completes a pays-at-least-$1 pair, whether such a side exists for that direction, and the combined cost at that moment.
   - Days: both recorders must have run all 24 h. **Dev = the first 8 such days from 2026-12-05; holdout = the next 8** (both inside TL1H's dev period, so TL1H's holdout stays closed).
   - Stop early: no dev cell with ≥ 20 pairs nets ≥ +1.5¢ per pair-share. Pick: highest dev lower bound among cells with ≥ 20 pairs.
   - **PASS (registered):** holdout net ≥ +1.5¢ per pair-share including lone legs, lower bound > 0, ≥ 30 pairs, ≥ $2/day at displayed size.
   - Print the dev and holdout commands with their dates.

## Output
`reports/tokyo/2026-12-01-late-fav-pair.md` on `research/lighter-late-fav`: verdict first (one line each for CS1, LF1, HP1 with the number that decides it), validation, CS1 table, LF1 dev table and top 10 cells, the frozen files, the HP1 identity check and descriptive table, every forward command with its date, disk days left and whether both recorders are alive, deviations from this brief. Commit code, frozen files and report; push the branch.
