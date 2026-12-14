# Dublin brief 2026-12-14 → 15: how NEX works, how participants react, where a niche could be

You are Claude Code on the **Dublin recorder box** (`ip-172-31-25-97`, eu-west-1, the box with `updown-rec`, `updown-act-poll`, `feeds-rec`, `hourly-rec`). Paper research only. Work unattended until **2026-12-15 08:00 UTC**. Read this whole brief before doing anything. Write the report as you go, commit and push it at least every 2 hours, so a crash loses little.

**Do not end your turn to ask a question.** The operator is asleep. Write the question in the report under "Operator decisions", pick the most conservative option, and carry on. When a part finishes, start the next one. If everything is done before the stop time, go back to Part C and test the next idea.

## Goals (in this order of importance; A and B feed C)
- **A. How the new backend works.** Polymarket's NEX matching engine went live 2026-12-14 (pause 06:00–08:00 UTC, trading from ~08:05). Measure what actually changed for a trader on this box: feed delivery, timestamps, book dynamics, fees, the taker delay.
- **B. How market participants are reacting.** Makers (quote speed, spread, depth, who gets picked off) and takers (who, how fast, at what P&L), before vs after the cut-over.
- **C. Find a profitable niche to exploit** under the new conditions, with a frozen plan, an honest fill model and a number that decides it. A forward shadow if something earns one.

## Hard rules
1. **No orders, no signing, no accounts.** Never read `.env`, SSM parameters, wallet or key files, `~/.config/polybolt.json`, `~/.bash_history`. No `sudo`. Public market data only. `nex/nex_probe.py` places live orders: **do not run it**, not even `--dry`.
2. **Wrong-box check.** If `hostname` is `ip-172-31-11-210` or `~/rd3-alt` exists, you are on dublin 2 (R-D3): write that in `~/OVERNIGHT-WRONG-BOX.txt` and stop.
3. **Never stop, restart, edit or reinstall** anything running on this box: `updown-rec`, `updown-act-poll`, `feeds-rec`, `hourly-rec`, every `shadow-*-SUB-BAR` unit, their timers, the archive script. Never run git commands that change the working tree of `~/dublin-retest/hourly-rec` (the recorders run from it) or `~/nex`. Patches go in the repo as files with commands for the operator.
4. **Closed data and frozen reads. Do not:**
   - read `~/hourly-rec` (H1 dev read is ~12-16);
   - read the logs or results of any SUB-BAR shadow (first read ≥ 12-17);
   - read `~/rd3-res`, `~/mom-res`, `~/breakout-res`, anything named `rd45`;
   - compute the **P&L of any Binance-triggered taker rule on BTC 5m books from 2026-11-30..12-13** before Part 0 is done (R3T holdout). Microstructure statistics on those days (quote survival, lags, spreads, counts) are allowed. Do not delete or archive those days.
   Say in the report which days each test read.
5. **The box is small: 3.8 GB RAM, already ~1.4 GB in swap.** One heavy job at a time: `systemd-run --user --scope -q -p MemoryMax=700M -p CPUQuota=80% nice -n 19 …`. Check `free -m`, `uptime`, `df -h ~` before each. Nothing heavy between 00:12 and 01:10 UTC. Stream one hour file at a time; never load a whole NEX day of `pm` rows (≈ 14M rows/day now, double the legacy rate).
6. **Disk:** report free space at start and end. Write under 2 GB in total. If free space falls below 12 GB, stop all your writers and say so.
7. **tmux:** always `-L research`. Never run git or python from `~`.
8. **Git:** worktree `~/overnight-1214`, branch `research/overnight-1214` (created from `origin/research/hourly-rec` by the operator before you start; if it is missing: `git -C ~/dublin-retest/hourly-rec worktree add -b research/overnight-1214 ~/overnight-1214 origin/research/hourly-rec`). Push that branch only; never a base branch, never `--force`. Before each commit, grep the staged diff for `secret|private|apikey|0x[0-9a-f]{64}` and inspect every hit. Code from other branches (`research/overnight-1208`, `research/rd3-tail`, `research/dublin-1125`, `research/wallet-dissect`) is copied or imported with `git show`, never edited in place. Python: `~/shadow-venv/bin/python`.
9. **Network:** public REST/WS only (Polymarket docs, Gamma, CLOB market channel, Data API v2; Binance; Hyperliquid info; Deribit; Lighter public). ≤ 2 requests/s per host. Cache responses under `~/overnight-1214/cache/`; never refetch. At most 3 extra Polymarket WS connections at a time, each ≤ 40 tokens.
10. **Freeze before reading.** For every rule you test: write `frozen/<ID>_plan.json` (rule, grid, data split, bar) and commit it before you compute a dev number. A holdout is read once. Count the cells you look at and say how many would clear the bar by chance.
11. **Never rely on a background timer to resume you.** Poll with short sleeps.
12. **Say what the data cannot show.** NEX data starts 12-14 ~08:05 UTC: under one day, and a quiet one. Every NEX number carries its n and a standard error. Nothing found tonight is deployable; the output is measurements, ranked candidates and at most one forward shadow.

## What we already know (do not re-learn it)
Read first, 30 min max: `~/briefs/brief-1214-nex-retest.md` (what NEX changed, every tested family, tonight's first read), `~/briefs/research-ledger.md`, `~/briefs/rd3-live-dublin.md`, `~/briefs/rd3-threshold-arms.md`, and `reports/dublin/2026-12-08-overnight.md` + `2026-12-08-nex-retest-list.md` on `research/overnight-1208`.
- **Announced:** Rust engine, sandbox p99 place 6.8 ms / cancel 3.9 ms; crypto taker delay **150 ms, cut to 100 ms on 12-18 15:00–16:00 UTC**; no fee change announced (0.05·p(1−p) BTC 5m/15m, 0.01 other crypto); WS `book` / `price_changes[]` carry `epoch` + `seq`; sizes to 6 dp; matched trades have an empty transaction hash until `CONFIRMED`.
- **First read (12-14, 17 signals, BTC 5m, Binance USD-M ≥ 8 bp / 500 ms, `nex/quote_decay.py`, output `~/nex-decay.csv`):**

  | Favoured quote still in the exchange's book | Legacy 12-01..14 (4,712) | NEX (17) |
  |---|---|---|
  | 100 ms after the Binance trade | 97% | 24% ± 10 |
  | 200 ms after | 90% | 6% ± 6 |
  | At the earliest Dublin match (`bn_lag` 107 + 3 + 150 ms ≈ 260 ms) | 81% | 6% (1 of 17) |
  | Taken by another taker / cancelled by the maker / stays | 11 / 87 / 3% | 35 / 53 / 12% |
- **Our feed got worse.** `pm_lag_ms` (local receipt − exchange timestamp) was ~9 ms p50 / ~17 ms p90 before; since the cut-over the best case is still 8–9 ms but the median swings 10–100 ms and the p90 80–470 ms from minute to minute. The recorder is not the cause (9% CPU, load 0.17). "Still shown in our feed" overstates what is takeable; in one traced signal the price had moved at the exchange before the Binance trade and reached us ~265 ms late.
- **Dublin gets Binance late:** `fut_lag` p10 101 ms, p50 up to 250 ms (Tokyo distance plus aggTrade batching); spot ~104 ms.
- **The fill-model trap (still true):** R-D3 BTC 2 bp paper +6.15¢/share, live from Dublin −4.3¢; filled signals were the losing half. A quote in our feed is not a fill.
- **Known holes:** recorder gap 12-05 14:00 → 12-08 22:54 UTC; trading pause 12-14 06:00–08:05. Dublin's feed stalls silently: drop any match on a local book older than 2 s.
- **Legacy verdict:** ~30 families, nothing cleared +1¢/share out of sample. About 20 died because the price was right (calibration), about 9 takers on speed, the makers on being picked off (1.1–1.4¢ lost in the first second).

## Fill model for tonight (use it everywhere; state any deviation)
- **Taker:** decision at local receipt of the triggering data; match time = that + 3 ms + **150 ms** (also report 100 ms); fill only if the price is in the **exchange-time** book at match time, at the size still there after prints between decision and match; limit = seen ask + 1¢ unless the rule says otherwise. Report the share fillable and the value of filled vs unfilled signals.
- **Maker:** `dsim` strict fills (through-print, size cap). Our quote changes take effect at decision + C ms, C ∈ {10, 50, 150}, and our decisions use locally received data only (so they inherit the feed lag). Report 1 s and 5 s markouts beside settlement.
- **Fees:** as above; check `fee_rate_bps` in NEX prints first (Part A5). No rebate.

## Part 0. R3T holdout read (cap 30 min; then those days are open)
The frozen late-tail read (`frozen/R3T_pick.json`, branch `research/rd3-tail`, command and rules in `reports/dublin/2026-11-30-rd3-tail.md`) is due on or after 12-14. Run it once, exactly as registered, on legacy data only. The recorder gap removes part of the holdout: follow the plan's rule for missing days; if it has none, use the available days inside 11-30..12-13, do not extend the window, and say so. If the command fails for a reason you cannot fix without changing the rule, do not improvise: record it, leave the days closed for rule P&L (rule 4), move on.

## Part A. How NEX works (target: done by 02:30 UTC)
1. **Docs, 20 min.** Polymarket docs (NEX pages, "How NEX works", changelog, status page): taker delay rules, cancel handling, WS sequencing, timestamps, rate limits, anything dated after 12-08. Quote with dates and URLs; mark what is primary.
2. **Feed delivery.** From `~/shadow-rec` `pm` rows, legacy (12-09..13) vs NEX: lag distribution per minute, per connection if recoverable, and against message rate (is the lag a burst queue?). Then a live read-only test, 30 min: one connection with 2 tokens (current BTC 5m) beside one with 40 tokens, same instant: does a lean subscription get the same events sooner? Log `epoch` / `seq`: gaps, reordering, duplicates. Result wanted: where the lag comes from and whether a different subscription layout removes it. This is the most actionable item of Part A: a fresher book than our current one changes every later number.
3. **Timestamps.** What does the `timestamp` on `book`, `price_change` and `last_trade_price` mean now? Print-to-book alignment (`dsim.match_times`: share of prints matched, offset distribution) legacy vs NEX; is `PRINT_FALLBACK_MS = 21` still right?
4. **Book dynamics, legacy vs NEX,** per asset (BTC, ETH, SOL, XRP, DOGE) × timeframe (5m, 15m) × time left: top-of-book updates per second, spread, size at the touch, quote lifetime, share of time empty or one-sided.
5. **Fees and parameters.** `fee_rate_bps` in prints after the cut; the hourly `clob-market` line that `updown-rec` logs (`journalctl -u updown-rec | grep clob-market`, before vs after): any delay, tick or minimum-size field that changed.
6. **Taker delay from public data.** What can be inferred without sending orders (for example the shortest gap between a quote appearing and being taken, or prints at prices that left the book ≥ 150 ms earlier) and what cannot. List the questions only the operator's order probe can answer.

## Part B. How participants react (target: done by 04:30 UTC)
1. **Makers vs Binance.** Extend `nex/quote_decay.py` (copy it, don't edit in place) to all five assets, 5m and 15m, thresholds 2 / 4 / 8 bp: exchange-time survival curves at 0–500 ms, taken / pulled / stays, legacy vs NEX. Where are makers still slow? Also the reverse: lead-lag between the Polymarket mid (exchange time) and Binance at 10 ms resolution: does the book move **before** the trade that completes the Binance move, and by how much?
2. **Takers.** From the `updown-act-poll` census (find its output with `systemctl cat updown-act-poll`; Data API `/v2/trades` per closed window) and `tr` prints: before (12-09..13) vs after: active wallets, concentration, maker / taker share if the API gives it, arrivals and departures, size, entry price and time-left distributions, fill timing relative to Binance moves. Who are the takers that hit within 45–190 ms of a Binance move, and what do they make per share at settlement?
3. **Who earns now.** Settled P&L per share of all taker prints by price bucket × time left, legacy vs NEX (this is also the calibration check for the ~20 calibration families: does win rate still equal the price within 1–2 points?). Markout of the resting side at 1 s / 5 s / settlement, legacy vs NEX: are makers picked off more or less than the 1.1–1.4¢ we measured?
4. **Volume and depth** per market per day, before and after.
5. Ten-line summary: who got faster, who left, who is paying whom.

## Part C. A niche to exploit (from ~04:30 to the stop time; start earlier with what A and B show)
Look where NEX made pricing slower or participants thinner, not where it made the race tighter. Pre-register each idea (rule 10); dev = NEX data to date, plus legacy days only as a before/after contrast. With under a day of data nothing can pass a holdout tonight: rank by dev lower bound and by how many NEX days a forward read needs. Start with these, add what A and B suggest:
1. **Slow corners.** Any asset × timeframe × time-left cell in B1 where the quote survives to our match time (≥ 50%) and the R-D3 signal has value at the seen ask (alts pay 0.01 fees; ETH 8 bp was +13.9¢ on paper before NEX).
2. **Polymarket as the signal.** If the book now reprices within tens of ms and sometimes before the Binance trade (B1), test whether a Polymarket up/down mid move predicts the next 1 s–5 min return on Binance / Hyperliquid perps, net of Hyperliquid taker fees and a 1 s entry delay. Needs no Polymarket fill. The operator already trades on Hyperliquid.
3. **Fast-pull maker.** Join or improve the touch on the less-contested cells, pull on a Binance move at C ms: does the 1 s markout turn positive at any C we could reach with a 107 ms signal lag? If it needs C < 10 ms and a Tokyo signal, say so.
4. **A fresher feed as the edge.** If A2 finds a subscription layout with materially lower lag, re-run the first-read table with it and say what changes.
5. **Settlement-side and slow markets.** The last 30 s under the new fill model (Chainlink and 60 s TWAP are in `~/feeds-rec`); daily / weekly crypto strike markets against Deribit-implied probability (from the 12-08 list, if not already closed there).
6. Your own, with a reason it is not already priced.

**Bar for a shadow:** dev net ≥ +1.0¢/share under the fill model above (≥ +0.5¢ for a maker rule with positive 1 s markout), 90% CI lower bound > 0 by window bootstrap, ≥ 100 fills. If one idea clears it, start **one** forward shadow (structure of the 12-08 shadows on `research/overnight-1208`, `--min-free-gb 12`, `MemoryMax=250M`, `CPUQuota=20%`, in `tmux -L research` session `nex1214` unless user linger is on; commit `deploy/shadow-<id>.service` and `docs/shadows.md` for the operator). If none clears it, start none and say which idea is closest and what data would settle it.

## Output
`reports/dublin/2026-12-14-overnight-nex.md` on `research/overnight-1214`:
1. **First lines, plain words:** how NEX differs for us (five numbers); who wins now; the top 3 niche candidates with the number that decides each and what it needs (NEX days, operator probe, Tokyo); whether a shadow runs.
2. Part 0 result. 3. Part A findings with tables. 4. Part B. 5. Part C: every idea, frozen plan, cells looked at, result. 6. Which of the ~30 legacy families tonight's data reopens, keeps closed, or cannot judge yet. 7. Data days read, disk at start/end, load, deviations from this brief, operator decisions.
Commit code, tests, frozen files, reports; push the branch.
