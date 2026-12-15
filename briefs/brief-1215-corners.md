# Dublin brief 2026-12-15: the corners last night did not reach

You are Claude Code on the **Dublin recorder box** (`ip-172-31-25-97`), in the same session, worktree (`~/overnight-1214`) and branch (`research/overnight-1214`) as last night's run. This brief continues `~/briefs/brief-1214-overnight-nex.md`. Work unattended until **2026-12-15 20:00 UTC**. Read this whole brief before doing anything. Write the report as you go; commit and push at least every 2 hours.

**Do not end your turn to ask a question.** Write it under "Operator decisions", take the most conservative option, carry on. When a part finishes, start the next. If everything is done before the stop time, deepen the corner with the best deciding number.

## Why this run
Last night (`reports/dublin/2026-12-14-overnight-nex.md`) covered speed and maker ideas on BTC/ETH/SOL/XRP/DOGE 5m and 15m: 28 ideas, nothing deployable, from this box we are ~50 ms late as a taker and −0.8 to −1.3¢ as a maker. It did **not** look at five things. Today is those five, in the order given under "Order of work". Do not re-run last night's cells.

## Hard rules
All twelve hard rules of `brief-1214-overnight-nex.md` stand unchanged (no orders, no signing, no key files, no `sudo`, nothing running is touched, closed data, one heavy job at a time under `MemoryMax=700M`, tmux `-L research`, push only `research/overnight-1214`, public data only at ≤ 2 requests/s per host with a disk cache, freeze before reading, no background timers to resume you, every NEX number with its n and error). Changes and additions for today:
1. **No authenticated endpoint of any kind.** Rewards and earnings endpoints that need an API key (`/rewards/user/…`, anything with L2 headers) are out. Public pages and public JSON only.
2. **Light background recorders are allowed today:** at most three at once, each in its own window of `tmux -L research` session `corners`, each under `systemd-run --user --scope -q -p MemoryMax=150M -p CPUQuota=15%`, each with `--min-free-gb 12`, writing compact files under `~/overnight-1214/cache/rec/`. Together under 1.5 GB on disk. Stop all of them before you finish and say so, unless one is worth keeping: then leave it running, name it in the first lines and give the stop command.
3. **Disk:** write under 3 GB in total today. Stop all your writers below 12 GB free.
4. **`~/hourly-rec` stays closed** (Part 2a says exactly what may be done).
5. `GET /book` polling: ≤ 5 requests/s in total across all your processes.
6. The quiet period 00:12–01:10 UTC does not occur in this run. The 12-18 maintenance is not today.

## Fill models
Taker and maker models as in last night's brief and report (exchange-time book; match at local receipt + 3 ms + 150 ms; `dsim` strict fills with the depth queue model of C15; `PRINT_FALLBACK_MS` 0 on NEX). Value takers at settlement **and** by the book 1 s / 5 s later, and say which one a bar is on before reading.

## Order of work
Start the background recorders of Part 4 and Part 2b in the first 20 minutes: they need hours of data. Then Part 1, Part 3, Part 5, Part 2, and Part 4's analysis last.

## Part 1. Liquidity rewards (first; facts within 90 minutes)
The hourly `clob-market` line shows a rewards rule on BTC 5m (min size 50, max spread 4.5¢). We have only ever counted maker **rebates** (0 below $200k of volume). Nobody on this project has checked whether the liquidity **rewards** programme pays on up/down markets.
1. **Facts.** Polymarket docs on liquidity rewards (scoring formula, two-sided requirement, sampling, epoch, minimum payout, how a pool is split, whether short-lived markets are pro-rated). Gamma fields for every up/down market type (`rewardsMinSize`, `rewardsMaxSpread`, `clobRewards` and its daily rate, start/end dates) and any public CLOB rewards listing. Quote with dates and URLs. **Is the daily rate above zero on 5m, 15m, 1h, 4h and daily crypto markets, yes or no, and how much per market per day?**
2. If it pays nothing on these markets: say so in one paragraph, close the corner, move on.
3. **If it pays:** freeze `frozen/R1_plan.json`, then estimate, per market type:
   - the pool per window and the competing score: the size resting inside the max spread, scored by the documented formula, from `~/feeds-rec/pmbook` (BTC, five levels) and from `GET /book` samples for the others;
   - our share for a two-sided quote of 50 / 100 / 200 shares at d = 1, 2, 3, 4¢ from the mid;
   - the cost: fills and their settlement and markout loss for that quote (`dsim` strict fills with the depth queue), inventory swing, capital tied up;
   - **net = reward − fill loss per day per $1,000 of capital**, with an interval, and the cell that maximises it.
   - Rank every rewarded crypto up/down market type by reward per unit of competing score. Then, as a pointer list only (no analysis), the 20 Polymarket markets of any kind with the highest reward per unit of resting size.
4. Do the mid-tier makers of B6 look like reward farmers (size ≥ 50, fills far from the touch, two-sided)?
5. A paper replay cannot confirm a payout. If the net is positive, write `docs/rewards-probe.md` for the operator: a one-day live test with the smallest qualifying two-sided quote, its caps and the number that decides it. Do not run it.

## Part 3. The up/down markets we do not record
1. **Census from Gamma:** every active up/down series on Polymarket (other crypto assets, other timeframes, and the "finance" up/down markets the docs mention beside crypto). Per series: underlying, settlement source, fee rate, taker-delay flag, rewards, volume per day, and from a short `GET /book` sample: spread, size at the touch.
2. Pick the three unrecorded series with the most volume. Record each for at least 90 minutes (market stream plus `GET /book` at 2/s, beside the lead price: Binance for crypto; for finance say which public real-time feed exists and use it, or say none does).
3. Measure what B1 measured: quote survival in exchange time after a lead move, taken / pulled / stays, the share of the 1 s move in the mid by T+300 ms. Compare with BTC 5m (16% alive at our match).
4. Any series where the quote survives ≥ 50% at our match: freeze a C8-style taker cell and read it. Say how many NEX days a decision needs.

## Part 5. What the mid-tier makers do (extend B6, do not repeat it)
Ranks 11–100 by maker volume earn +0.4 to +0.7¢/share at 2–30 s on BTC 5m; our best replica is −0.8¢. Find the difference.
1. From the census joined to the five-level depth file, per fill of that tier against the rest: distance from the touch and the mid when filled, depth ahead at that level, time left, whether the same wallet has the other side resting or filled in the same window, size, time since the last Binance 2 / 4 bp move, whether the wallet's fills stop in the 100–500 ms before a move (a pull we cannot see directly), hold to settlement or sell.
2. Stability: are the same wallets positive on each of 12-09..12-15? How many shares a day and how much capital does one of them use?
3. One mechanical rule that reproduces their fills better than C15F does. Freeze it, replay it with strict fills at C = 10 / 50 / 150 ms, report 1 s / 5 s markouts and settlement. If the rule needs something this box cannot have (a signal earlier than Binance trades, sub-10 ms cancels), say exactly what.

## Part 2. Slower markets
**2a. 1h / 4h up/down (H1).** The plan is `frozen/H1_plan.json` on `research/dublin-1125`. **Do not open any price, book, print or resolution file under `~/hourly-rec`.** Allowed: file names, sizes and row counts, to work out the start date D by the plan's own wording (both recorders ≥ 23 h; note `feeds-rec` lost `twap60` from 11-30 to 12-09), and from D the true dev and holdout read dates. Then write the evaluator the plan describes, with a test on synthetic data, so the dev read is one command when its date comes. Say in the first lines when that is.

**2b. Daily and weekly crypto strike and range markets against Deribit.** Not latency-bound.
1. List the active BTC / ETH daily and weekly strike / range markets (Gamma): strike, expiry, settlement source and its exact rule, fee rate, volume, spread, depth.
2. Background sampler (one of the three recorder slots): every 5 minutes until the stop time, the Polymarket book of each (`GET /book`) and the Deribit surface around each strike and expiry (public API: forward, the two nearest expiries, strikes either side; digital probability from a tight call spread, interpolated in total variance).
3. Freeze `frozen/D1_plan.json` before computing a gap. Then: the gap between the Deribit-implied probability and the Polymarket ask / bid after the fee; how much size sits at that price; how long a gap > 3¢ lasts; whether it closes towards Deribit or Deribit towards it. State the settlement mismatch (which index, which minute, TWAP or tick) and what it is worth in ¢.
4. History, as far as public data allows (Data API `/v2/prices-history`, Deribit public trades or DVOL): did past gaps of this size converge and pay? If the history is too thin to say, say so and give the number of days the sampler has to run.

## Part 4. An earlier signal
Last night: the takers who win match by T+210 ms and are not reacting to the trade feed we have; a quarter of the favoured asks are gone within 4 ms of the Binance stamp; every 50 ms is worth about 1.5¢/share on BTC 5m. Our signal is Binance USD-M `aggTrade`, which reaches this box 102 / 123 / 253 ms after the trade (p10 / p50 / p90).
1. **Recorder (start it first):** Binance USD-M BTCUSDT and ETHUSDT `bookTicker` and `trade` (if the stream exists) beside `aggTrade`, compact binary (local µs, event ms, bid, ask, sizes, or price and size). At least 6 hours.
2. Per stream: the delay at this box. Then a signal on the `bookTicker` mid (≥ 4 bp in 500 ms, same debounce): how many ms before the `aggTrade` signal does it fire (distribution), how many false or extra signals.
3. Freeze `frozen/C29_plan.json`. Re-run the 4 bp chase of C8 on BTC 5m and ETH 5m with the earlier signal at this box's real match time, on the hours your recorder covers: value by the book 1 s and 5 s later and at settlement, beside the `aggTrade` signal on the same hours. Bar: last night's (+1.0¢ at both 1 s and 5 s with the 90% low above 0, ≥ 40 fills), then settlement.
4. If time: do OKX, Bybit or Hyperliquid BTC perps move before Binance at the moment of a 4 bp move, as received here (one 2-hour recording, public streams)? And a prediction check: do features 100 ms before the move (book imbalance, signed trade flow, the size of the move so far) predict that 4 bp will be crossed, and what does firing early cost in false signals?
5. Say what a trigger box in Tokyo would gain over this one for each finding, and what cannot be known from Dublin.

## Part 6. Read-only housekeeping (20 minutes, any time)
- Why did `~/dublin-retest/winners.csv` stop at 12-04? Read the unit, timer and journal; give the operator the command that restarts or backfills it. Do not run it.
- Read the **code** (not the logs or results) of the running `shadow-*-SUB-BAR` shadows: does any take the tick at the window start as the strike? Settlement uses the 60 s TWAP. Say which, and what it changes.

## Bar for a shadow
As last night; at most one, taker or maker, only for a cell you believe after its own cross-checks. A rewards strategy cannot be shadowed on paper for its payout: it gets the operator probe document instead.

## Output
`reports/dublin/2026-12-15-corners.md` on `research/overnight-1214`:
1. **First lines, plain words:** one line per corner (rewards, unrecorded markets, mid-tier makers, 1h/4h, strikes against Deribit, earlier signal): open, closed or needs X, with the number that decides it; whether anything is worth the operator's money or a live probe now; which recorder, if any, is still running.
2. One section per part, with tables, the frozen plans, the cells looked at and how many would pass by chance.
3. Data read, disk at start and end, recorders started and stopped, deviations, operator decisions.
Commit code, tests, frozen files and the report; push the branch.
