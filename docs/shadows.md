# Paper shadows started 2026-12-09 (Dublin recorder box)

Three paper services from the overnight session of 2026-12-08/09 (`reports/dublin/2026-12-08-overnight.md`). **All three are `SUB-BAR`: no rule passed its bar.** They were started because the brief asks for three shadows by 06:00 UTC and says to fill empty slots with the rules that have the highest validation lower bound. They exist to measure real fill conditions, not as candidates.

- **Paper only.** Public websockets and public REST. No keys, no signing, no orders, no account.
- **Where they run:** `tmux -L research`, session `shadows`, one window each (`Linger=no` on this box, so user units would not survive a logout). **A reboot or a tmux restart stops them.** Unit files for a proper install are in `deploy/shadow-*-SUB-BAR.service`.
- **Code:** `shadow/common.py` (book, feeds, log, fill test), `shadow/updown.py` (W3, W6), `shadow/dv1.py`, `shadow/summary.py`. The book class, the Gamma lookups and the websocket loops are copied from `poly-maker` `research/rd3_live/rd3_live.py`.
- **Logs:** `~/shadows/<id>/YYYY-MM-DD.jsonl`, one JSON object per line, a new file each UTC day. Events: `start`, `decision`, `signal`, `check`, `fill` / `nofill`, `settle`, `hb` (one a minute), `error`; DV1 also `quote` and `markets`.
- **Disk guard:** each service stops writing while less than 12 GiB is available on the disk and resumes when space returns (`--min-free-gb 12`).

## Fill model (the same for all three)
1. At the decision time the rule looks at the book. If it signals, a hypothetical 5-share taker buy is logged with limit = seen ask + 1¢.
2. The order is taken to reach the book **1,000 ms later**. It fills at the ask shown then, if that ask ≤ limit and at least 5 shares are shown.
3. Nothing fills on a stale feed: the market's socket must have delivered a frame (data, or the PONG to our 1-second PING) within the last 2 s, at the decision and at the check.
4. The book is also logged at +250, +500 and +2,000 ms (`check` rows), so a read can show how the value changes with the delay. 1,000 ms is the minimum that counts, not a pessimistic case: live R-D3 fills at ~1 s were the losing half of the signals, and a paper book cannot show that selection.
5. Settlement comes from Gamma once the market is closed. `net` = payout − price paid − fee. `net_at_seen_ask` values every signal at the ask seen at the decision, for comparison.

## The three services

| | `dv1-SUB-BAR` | `w3-SUB-BAR` | `w6-SUB-BAR` |
|---|---|---|---|
| tmux window | `shadows:dv1-SUB-BAR` | `shadows:w3-SUB-BAR` | `shadows:w6-SUB-BAR` |
| Command | `shadow/dv1.py --dir ~/shadows/dv1-SUB-BAR` | `shadow/updown.py --rule w3 --dir ~/shadows/w3-SUB-BAR` | `shadow/updown.py --rule w6 --dir ~/shadows/w6-SUB-BAR` |
| Frozen plan, cell | `frozen/DV1_plan.json`, θ = 0.05, h = 3 | `frozen/W3_plan.json`, `15m L240 ask(0.00,0.10] btc+eth` | `frozen/W6_plan.json`, `btc 15m d=-10s theta=2bp` |
| Markets | Polymarket `bitcoin-above-on-<date>` and `ethereum-above-on-<date>` (11 strikes each, resolve 17:00 UTC on the Binance 1m close) | BTC and ETH 15m up/down | BTC 15m up/down |
| What it tests | Is the Polymarket price away from the Deribit-implied probability by more than spread + fee, and does buying the cheap side pay? | Buying any side offered at ≤ 10¢ with 240 s left | Buying the side with a ≥ 2 bp head start against the 60 s TWAP strike, 10 s before the window opens, if its ask ≤ 60¢ |
| Dev result | +13.13¢/share [+3.23, +22.45], 44 trades (mid + 1¢ assumed) | −0.52¢ [−1.33, +0.34], 1,153 fills | +4.52¢ [+0.25, +8.64], 364 fills |
| Validation result | +10.23¢ [−2.09, +22.29], 21 trades | −1.88¢ [−2.93, −0.72], 374 fills | −7.73¢ [−13.67, −1.76], 191 fills |
| Why it is sub-bar | Under 150 trades; forecast test not significant; buying No always made +6 to +8¢ in the same falling market | Loses, significantly | Fails validation |
| What we learn | The real bid/ask on the daily strikes every minute (the dev test assumed 1¢ half-spread), and whether the gap closes | How long 1–10¢ quotes really stay, on a live feed with stall detection | Whether pre-open quotes can be hit a second later |
| Expected signals | ~5 a day at any horizon with a gap ≥ 3¢; ~1.5 a day in the cell | ~75 a day | ~40 a day |

**Not started: W1** (`shadow/updown.py --rule w1`, BTC 5m). Its validation lower bound (−11.96¢, 19 fills) is higher than W6's, but it conditions on Binance and trades BTC 5m books, which the brief closes until 12-14 for the R3T holdout. From 2026-12-14 it can replace W6: `tmux -L research new-window -t shadows -n w1-SUB-BAR 'cd ~/overnight-1208 && ~/shadow-venv/bin/python shadow/updown.py --rule w1 --dir ~/shadows/w1-SUB-BAR'`.

## Reading them

- **First read: on or after 2026-12-17** (seven full UTC days, 12-10..12-16). Read once. Polymarket's engine switch is expected on 12-14 06:00–08:00 UTC: report the days before and after separately.
- **Command:** `~/shadow-venv/bin/python shadow/summary.py ~/shadows/<id>` (add `--cell-only` for DV1 to keep only the frozen cell). It prints, per day: decisions, signals, fills, the share still hittable at each delay, settled fills, win rate, net ¢/share of the fills, and the value of all signals at the seen ask.
- **Pass bar (W3, W6):** settled fills ≥ 150, net ≥ +1.0¢/share, 90% CI lower bound > 0 with a bootstrap by window, ≥ 60% of days positive. A pass makes the rule a candidate for a registered holdout, nothing more.
- **Kill (any of the three):** net ≤ −2¢/share with the 90% upper bound below 0 on ≥ 60 settled fills: stop the service.
- **DV1:** the cell (θ = 0.05, h = 3) gives about 1.5 signals a day, so it cannot reach 150 fills in a week. Registered here, before any shadow data: the primary set is **all signals with |gap| ≥ 0.05 at any horizon**; main read at 150 settled fills or on 2027-01-31, whichever comes first; same bar, bootstrap by event-day. The 12-17 read is descriptive: median spread by strike distance and horizon (`quote` rows), the distribution of model − mid, and the kill check.
- **Health:** the last `hb` line shows `rows_per_min`, `mb_per_hour`, connects, `errors`, `free_gb`. `tmux -L research attach -t shadows` shows start and error lines.

## Stopping
- One: `tmux -L research kill-window -t shadows:<id>`. All: `tmux -L research kill-session -t shadows`.
- If installed as units: `sudo systemctl disable --now shadow-<id>`.
- Logs can be deleted at any time; nothing else depends on them.
