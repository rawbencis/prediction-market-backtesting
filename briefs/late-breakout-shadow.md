# Late-breakout taker: live shadow test (Polymarket 5 assets × 5m/15m, Lighter BTC/ETH 15m)

**Status (2026-11-13): running. The recorder was CPU-starved from 11 Nov until CPU was freed on 13 Nov: it ran at nice 10 on a saturated box, and Polymarket closed its socket with 1013 "slow consumer". Days before 2026-11-13 are plumbing checks only. The test counts from 2026-11-13 (`report --since 2026-11-13`). At about 11 BTC 5m fills a day, 500 fills takes about 6 weeks.**

Background: Study 4 in `same-token-walkforward-findings.md`. In June–July a token's first-ever late breakout kept running for about 1 s: +4–5¢/share at 0–250 ms, about +1.5¢ at 500 ms, and nothing by 2 s.

## Rule (frozen 2026-11-12, before any shadow data was read)
- **Trigger:** a token's ask reaches a level X in {60, 65, 70, 75, 80}¢ that it hadn't reached earlier in the window (it was below X on an earlier valid quote), within the last 60 s.
- **One trade per market:** the earliest such trigger.
- **Order:** FAK buy of 5 shares, price cap = trigger ask + 5¢. Diagnostic caps: +2¢ and 99¢.
- **Primary (the only pre-registered test):** Polymarket BTC 5m, `tokyo` scenario, cap +5¢.
  - **Pass:** ≥ 14 settled days, ≥ 500 fills, net ≥ +1.0¢/share with day-bootstrap 90% CI lower bound > 0, and positive per attempt.
  - **Kill:** CI upper bound < +1.0¢ after 14 days.
- **Exploratory (descriptive only):**
  - ETH/SOL/XRP/DOGE 5m;
  - all assets 15m, last 60 s, plus last 180 s for 15m;
  - the `colo` and fixed-latency scenarios;
  - all Lighter variants.
  
  An exploratory row that looks good needs its own fresh 14 days with its rule frozen first.
- **Data-hygiene amendments (the trigger is unchanged):**
  - 2026-11-12: a market is dropped if its first trigger row reached the recorder more than 1 s late (recorder backlog). Every dropped market is counted in the report.
  - 2026-11-13: the count starts on 2026-11-13, the first day after the recorder's CPU starvation was fixed.

## First look: 11 Nov (one day, recorder under load; not a result)
- **No data bug:** no rows without an exchange timestamp (0 of 25.4M).
- **Late books are wide in November, and the trigger fires on wide spreads.**
  - Median spread at the trigger: BTC 9¢, ETH 11.5¢, SOL 16¢, XRP 20¢, DOGE 54¢. In June–July, 37% of BTC triggers had a spread ≤ 3¢.
  - Wins follow the mid, not the ask: 57% won, against an average mid of 65¢ and ask of 76¢.
  - By spread at the trigger (net per share, colocated fill at any price):
    - ≤ 3¢: n 8, −4.5¢
    - 3–10¢: n 27, −13.8¢
    - 10–20¢: n 31, −12.1¢
    - > 20¢: n 40, −32.1¢
  - So the −20 to −65¢ on alts is the half-spread paid on books with almost nothing in them.
  - BTC 5m: 19 trades, 14 won. Too few to read.
- **Recorder backlog:** 19 of 106 trigger rows arrived 1.4–23.6 s late.
  - Cause, found 2026-11-12: the box had no idle CPU and was 3.2 GB into swap. The recorder ran at nice 10, its 90th-percentile receive delay reached 0.5–1.2 s, and there were 655 reconnects.
  - This also affects the lead-lag shadow (`tokyo` / `colo-X`) for the same period.
- **Early stop:** if BTC 5m's median spread at the trigger stays ≥ 5¢ after a week of clean data, close the study. A taker can't pay half a 5¢+ spread plus the fee from a +4–5¢ edge.

## Execution scenarios
- **Polymarket `tokyo`:** lands rx + d10 + proc + hold after the trigger row.
  - rx = that row's receive delay on the box.
  - d10 = the day's p10 receive delay, used as the one-way order transit.
  - proc = 10 ms.
  - hold = the exchange taker hold, 50 ms by default. Check it with `shadow_rec.py check`.
- **Polymarket `colo`:** 1 + 1 + proc + hold.
- **`L100` / `L250` / `L500` / `L1000`:** fixed delays, comparable with the June–July backtest.
- **Lighter `lt`:** the same rule on Lighter's own book. Taker hold 300 ms (`std`) or 140 ms (`prem`). Fee 1%·p(1−p) (`--lt-fee`; account 90843 pays 0.85%). Fills walk Lighter's 3 recorded price levels.
- **Lighter `pm>lt`:** a Polymarket 15m trigger, bought on Lighter at ≤ the Polymarket trigger ask + cap, timed from the Polymarket receipt on the box. On 11 Nov Lighter's ask sat a median 15¢ below Polymarket's at the trigger (Lighter's book is wide too); only 3–22 trades so far.
- **Winners:** Polymarket Gamma. Lighter rows use the Polymarket winner too, since Lighter's outcome agreement is measured in `lighter_eval` S3.

## Run on EC2 (`~/lighter-flips`, next to `shadow_eval.py` / `lighter_eval.py`)
```
python3 shadow_rec.py check                      # confirm today's taker delay; pass it as --taker-delay-ms
python3 breakout_shadow.py eval --rec ~/shadow-rec --lt ~/lighter-data --res ~/breakout-res --taker-delay-ms 50
python3 breakout_shadow.py report --res ~/breakout-res --since 2026-11-13
```
- `eval` writes one CSV per finished UTC day and skips days already done. Run it daily (cron at 00:20 UTC); raw recordings are pruned after 14 days.

## Code
`breakout_shadow.py`, `test_breakout_shadow.py`. Branch `research/breakout-shadow` (local, based on `research/lighter-flips`), commits `c2a4a25` (rule), `ede4d3d` (backlog filter, spread table), `a5284d4` (`--since`).

## Limits
- Polymarket fills see only the top level (≥ 5 shares at ≤ cap); deeper levels aren't recorded.
- One order's own fill doesn't move the recorded book; other takers racing for the same ask aren't modelled.
- Clock offsets between the box and the venues are folded into rx.
