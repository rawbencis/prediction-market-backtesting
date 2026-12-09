# Paper shadows started 2026-12-09 (Dublin recorder box)

Three paper services from the overnight session of 2026-12-08/09 (`reports/dublin/2026-12-08-overnight.md`). **All three are `SUB-BAR`: no rule passed its bar.** The first three started at 00:30 UTC; at 01:15 UTC `w6-SUB-BAR` was replaced by `dt1-SUB-BAR`. They were started because the brief asks for three shadows by 06:00 UTC and says to fill empty slots with the rules that have the highest validation lower bound. They exist to measure real fill conditions, not as candidates.

- **Paper only.** Public websockets and public REST. No keys, no signing, no orders, no account.
- **Where they run:** `tmux -L research`, session `shadows`, one window each (`Linger=no` on this box, so user units would not survive a logout). **A reboot or a tmux restart stops them.** Unit files for a proper install are in `deploy/shadow-*-SUB-BAR.service`.
- **Code:** `shadow/common.py` (book, feeds, log, fill test), `shadow/updown.py` (W3, W6, W1), `shadow/dv1.py` (DV1; DT1 with `--mode touch`), `shadow/summary.py`. The book class, the Gamma lookups and the websocket loops are copied from `poly-maker` `research/rd3_live/rd3_live.py`.
- **Logs:** `~/shadows/<id>/YYYY-MM-DD.jsonl`, one JSON object per line, a new file each UTC day. Events: `start`, `decision`, `signal`, `check`, `fill` / `nofill`, `settle`, `hb` (one a minute), `error`; DV1 also `quote` and `markets`.
- **Disk guard:** each service stops writing while less than 12 GiB is available on the disk and resumes when space returns (`--min-free-gb 12`).

## Changes after the start
- **05:13 UTC, `dt1` and `dv1` restarted with two changes** (before the first decision on the new day's markets): a decision now needs a two-sided quote no wider than 10¢ (new markets open with a 0.1¢ bid and a 45¢ ask, whose mid means nothing), logged as `spread`; and after a restart the service reloads unsettled signals and already-decided horizon marks from its own log, so a restart loses nothing but the minute quotes while it is down. Heartbeat counters restart from zero; `shadow/summary.py` counts from the log and is not affected.

## Fill model (the same for all three)
1. At the decision time the rule looks at the book. If it signals, a hypothetical 5-share taker buy is logged with limit = seen ask + 1¢.
2. The order is taken to reach the book **1,000 ms later**. It fills at the ask shown then, if that ask ≤ limit and at least 5 shares are shown.
3. Nothing fills on a stale feed: the market's socket must have delivered a frame (data, or the PONG to our 1-second PING) within the last 2 s, at the decision and at the check.
4. The book is also logged at +250, +500 and +2,000 ms (`check` rows), so a read can show how the value changes with the delay. 1,000 ms is the minimum that counts, not a pessimistic case: live R-D3 fills at ~1 s were the losing half of the signals, and a paper book cannot show that selection.
5. Settlement comes from Gamma once the market is closed. `net` = payout − price paid − fee. `net_at_seen_ask` values every signal at the ask seen at the decision, for comparison.

## The three services

| | `dt1-SUB-BAR` | `dv1-SUB-BAR` | `w3-SUB-BAR` |
|---|---|---|---|
| tmux window | `shadows:dt1-SUB-BAR` | `shadows:dv1-SUB-BAR` | `shadows:w3-SUB-BAR` |
| Command | `shadow/dv1.py --mode touch --dir ~/shadows/dt1-SUB-BAR` | `shadow/dv1.py --dir ~/shadows/dv1-SUB-BAR` | `shadow/updown.py --rule w3 --dir ~/shadows/w3-SUB-BAR` |
| Frozen plan, cell | `frozen/DT1_plan.json`, `DT1_pick.json`: gap ≥ 5¢ at 20 h | `frozen/DV1_plan.json`: gap ≥ 5¢ at 3 h | `frozen/W3_plan.json`: `15m L240 ask(0.00,0.10] btc+eth` |
| Markets | "What price will Bitcoin / Ethereum hit on <date>?": reach and dip strikes, resolve Yes at the first Binance 1m high/low through the strike within the ET day (05:00–05:00 UTC) | `bitcoin-above-on-<date>`, `ethereum-above-on-<date>` (11 strikes each, Binance 1m close at 17:00 UTC) | BTC and ETH 15m up/down |
| What it tests | Is the touch probability implied by Deribit vol above or below the Polymarket price by more than spread + fee, and does buying the cheap side pay? | The same for the end-of-day digital | Buying any side offered at ≤ 10¢ with 240 s left |
| Dev result | +21.13¢/share [+7.92, +33.74], 52 trades (mid + 1¢ assumed) | +13.13¢ [+3.23, +22.45], 44 trades | −0.52¢ [−1.33, +0.34], 1,153 fills |
| Validation result | +24.52¢ [+2.74, +41.77], 38 trades; forecast test −0.0476 [−0.0988, −0.0007] | +10.23¢ [−2.09, +22.29], 21 trades | −1.88¢ [−2.93, −0.72], 374 fills |
| Why it is sub-bar | On Sep–Oct (flat market, registered test DT1b) the rule made +3.92¢ [−0.25, +8.03] on 257 trades, 47% of event-days positive: fail. In November: under 150 trades; 53% of event-days positive (bar 60%); with model and market price taken at the same timestamp the forecast test is no longer significant (−0.0286 [−0.0818, +0.0199]) though the rule stays positive; 80% of trades are Yes buys in a month when touches were underpriced | Under 150 trades; forecast test not significant; buying No always made +6 to +8¢ in the same falling market | Loses, significantly |
| What we learn | The real bid/ask on touch markets every minute and the rule's result at the real ask, out of the high-vol month | The real bid/ask on the daily strikes and whether the gap closes | How long 1–10¢ quotes really stay, on a feed with stall detection |
| Expected signals | ~10 a day at any horizon with a gap ≥ 3¢; ~3 a day in the cell | ~5 a day; ~1.5 in the cell | ~75 a day |

**Stopped after 40 minutes: `w6-SUB-BAR`** (W6, BTC 15m head start; validation −7.73¢ [−13.67, −1.76]). It held the third slot until DT1 was tested; DT1's validation lower bound is higher, and the brief gives the slots to the highest lower bounds. Its short log stays in `~/shadows/w6-SUB-BAR/`. To run it again: `tmux -L research new-window -t shadows -n w6-SUB-BAR 'cd ~/overnight-1208 && ~/shadow-venv/bin/python shadow/updown.py --rule w6 --dir ~/shadows/w6-SUB-BAR'`.

**Not started: W1** (`shadow/updown.py --rule w1`, BTC 5m; validation +4.60¢ [−11.96, +20.35], 19 fills). It conditions on Binance and trades BTC 5m books, which the brief closes until 12-14 for the R3T holdout. From 2026-12-14: `tmux -L research new-window -t shadows -n w1-SUB-BAR 'cd ~/overnight-1208 && ~/shadow-venv/bin/python shadow/updown.py --rule w1 --dir ~/shadows/w1-SUB-BAR'`.

## Reading them

- **First read: on or after 2026-12-17** (seven full UTC days, 12-10..12-16). Read once. Polymarket's engine switch is expected on 12-14 06:00–08:00 UTC: report the days before and after separately.
- **Command:** `~/shadow-venv/bin/python shadow/summary.py ~/shadows/<id>` (add `--cell-only` for DV1 or DT1 to keep only the frozen cell). It prints, per day: decisions, signals, fills, the share still hittable at each delay, settled fills, win rate, net ¢/share of the fills, and the value of all signals at the seen ask.
- **Pass bar (W3):** settled fills ≥ 150, net ≥ +1.0¢/share, 90% CI lower bound > 0 with a bootstrap by window, ≥ 60% of days positive. A pass makes the rule a candidate for a registered holdout, nothing more.
- **Kill (any of the three):** net ≤ −2¢/share with the 90% upper bound below 0 on ≥ 60 settled fills: stop the service.
- **DV1 and DT1:** the frozen cells give about 1.5 and 3 signals a day, so they cannot reach 150 fills in a week. Registered here, before any shadow data, for each of the two: the primary set is **the first signal of each market with |gap| ≥ 0.05, at whatever horizon it appears** (one trade per market); main read at 150 settled fills or on 2027-01-31, whichever comes first; bar: net ≥ +1.0¢/share at the real ask, 90% CI lower bound > 0 by event-day bootstrap, ≥ 60% of event-days positive. Report Yes buys and No buys separately, reach and dip strikes separately, and the always-Yes and always-No benchmarks from the `quote` rows (in history, dip strikes resolved 6–15¢ above their price and reach strikes 4–9¢ below it, in both regimes). The 12-17 read is descriptive: median spread by strike distance and horizon (`quote` rows), the distribution of model − mid, and the kill check.
- **Health:** the last `hb` line shows `rows_per_min`, `mb_per_hour`, connects, `errors`, `free_gb`. `tmux -L research attach -t shadows` shows start and error lines.

## Benchmarks registered for the 12-17 read (from the `quote` rows; no parameter to tune)
In the Sep–Dec samples upside looked overpriced on these markets; the out-of-sample read on June–August (B1, report §5 D7) says that was drift: buying No on every above-K market lost 3.2¢ [−9.2, +2.9]. The benchmarks stay as controls for the DV1 and DT1 reads, not as hopes. Forward, valued at the real ask at the first `quote` row at or after each horizon mark, 5 shares, fee 0.01·p(1−p), held to resolution:
- **B1 (dv1 log):** buy No on every "above K" market whose mid is between 20¢ and 80¢, at 24 h before resolution.
- **B2 (dt1 log):** at 20 h before the end, buy Yes on every dip strike and No on every reach strike whose mid is between 5¢ and 95¢.
- Report net ¢/share with a 90% CI by event-day bootstrap, for 12-10..12-16. Bar to call it a candidate for a registered holdout: ≥ +1¢/share, lower bound > 0, ≥ 150 trades, ≥ 60% of event-days positive. A week will not reach that; say what it shows and extend.

## Stopping
- One: `tmux -L research kill-window -t shadows:<id>`. All: `tmux -L research kill-session -t shadows`.
- If installed as units: `sudo systemctl disable --now shadow-<id>`.
- Logs can be deleted at any time; nothing else depends on them.
