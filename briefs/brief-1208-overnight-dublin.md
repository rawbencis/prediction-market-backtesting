# Dublin brief 2026-12-08 → 09: overnight strategy sweep, wallet scout, three shadows

You are Claude Code on the **Dublin recorder box** (eu-west-1, the box with `updown-rec`, `updown-act`, `feeds-rec`, `hourly-rec`). Paper research only. Work unattended until **2026-12-09 08:00 UTC**. Read this whole brief before doing anything. Write the report as you go, commit and push it at least every 2 hours, so a crash loses little.

**Do not end your turn to ask a question.** The operator is asleep. Write the question in the report under "Operator decisions", pick the most conservative option, and carry on. When a part finishes, start the next one. When everything is done before the stop time, go back to Part C and scout the next wallet.

## Goals (in this order)
- **A.** Re-review every strategy tested so far and say which, if any, could be deployed profitably on **Lighter** (binaries 15m/1h, and perps).
- **B.** Of the strategies that failed on Polymarket, list those to re-test when Polymarket's new backend goes live (expected **2026-12-14**), with the exact re-test and a pre-registered bar.
- **C.** Scout profitable crypto wallets one by one, reverse-engineer each into a mechanical rule, test it, and loop until **three paper/shadow services** run on live market data.
- **D.** Your own ideas for a profitable strategy, directional risk allowed (forecasting / alpha model). The best one may take a shadow slot.

## Hard rules
1. **No orders, no signing, no accounts.** Never read `.env`, SSM parameters, wallet or key files, `~/.bash_history`. No `sudo`. Public market data only.
2. **R-D3 stays as it is until 12-14.** It runs in shadow on **dublin 2** (`rd3-paper-*` units, `~/rd3-alt`, `~/rd3-live*`). Never touch dublin 2. If `hostname` is `ip-172-31-11-210` or `~/rd3-alt` exists, you are on the wrong box: write that in `~/OVERNIGHT-WRONG-BOX.txt` and stop.
3. **Never stop, restart, edit or reinstall** the running services on this box: `updown-rec`, `updown-act`, `feeds-rec`, `hourly-rec`, their timers, the archive script. Patches go in the repo as files with commands for the operator.
4. **Closed data and frozen reads. Do not:**
   - evaluate any Binance-triggered taker rule on BTC 5m books from **2026-11-30..12-13** (R3T holdout, read once on/after 12-14), and do not delete or archive-with-delete those days;
   - read `~/hourly-rec` beyond what `frozen/H1_plan.json` allows (dev read is ~12-16, not tonight);
   - read `~/rd3-res`, `~/mom-res`, `~/breakout-res`, anything named `rd45`.
   Any other recorded data may be used. Say in the report which days each test read.
5. **One heavy job at a time:** `systemd-run --user --scope -q -p MemoryMax=800M -p CPUQuota=80% nice -n 19 …`. Check `free -m`, `uptime`, `df -h ~` before each. Nothing heavy between 00:12 and 01:10 UTC. Stream one hour/day file at a time.
6. **Disk:** report free space at the start and end. Write under 2 GB in total tonight, and the three shadows together under 300 MB/day. If free space falls below 12 GB, stop all your writers and say so.
7. **tmux:** always `-L research`. Never run git or python from `~`.
8. **Git:** worktree `~/overnight-1208`, new branch `research/overnight-1208` from `origin/research/dublin-1125`. Push that branch only; never `main`, never `--force`. Before each commit, grep the staged diff for `secret|private|apikey|0x[0-9a-f]{64}` and inspect every hit. Code you reuse from other branches is copied or imported, never edited in place.
9. **Network:** public REST/WS only (Polymarket Gamma/CLOB/Data API, Binance, Lighter public API, Deribit, Hyperliquid info). ≤ 2 requests/s per host. Cache responses on disk; never refetch.
10. **Freeze before reading.** For every rule you test: write `frozen/<ID>_plan.json` (rule, grid, data split, bar) and commit it before you compute a dev number. A holdout is read once. Count the cells you look at and say how many would clear the bar by chance.
11. **Never rely on a background timer to resume you.** Poll with short sleeps.

## What we already know (do not re-learn it)
Read first, 30 min max: `~/briefs/research-ledger.md`, `~/briefs/rd3-live-dublin.md`, `~/briefs/rd3-threshold-arms.md`, `~/briefs/brief-1203-lighter-rd3.md` (all from branch `claude/project-thread-zxae5w`, folder `briefs/`), and `docs/box-dublin.md`, `docs/research-index.md` on `research/dublin-1125`. Any other project doc named in the ledger is in the same `briefs/` folder if present; otherwise use the repo report it cites.
- **Polymarket 5m/15m up/down, at our speed:** ~30 families, nothing clears +1¢/share net out of sample. Prices are calibrated (win rate = ask within 1–2 pts). Resting fills lose 1.1–1.4¢ in the first second. Takers pay the spread plus first-second adverse selection.
- **The fill-model trap.** R-D3 BTC 2 bp: paper +6.15¢/share; live from Dublin −4.3¢ on 108 fills; filled signals won 44%, unfilled 59%. Orders are processed **~1 s after send** at signal time. "Still shown in our feed at +X ms" is **not** a fill. Every taker shadow tonight must value fills at the book **≥ 1,000 ms after the signal** and report the share of signals still fillable then; that is the minimum, not the pessimistic case.
- **Feed stalls:** Dublin's Polymarket feed stalls silently. Drop any match on a book older than 2 s.
- **Chainlink 1 s candles are smoothed** (vol ×5.8 per √s at 120 s). Don't build fair value on 1 s Chainlink returns.
- **Fees:** Polymarket taker 0.05·p(1−p) BTC 5m/15m, 0.01·p(1−p) other crypto up/down (since 11-21). Lighter binaries 0.01·p(1−p). Check perps' fees on the venue's docs, don't assume.
- **Lighter:** engine in AWS Tokyo; from Dublin you are ~200 ms+ away. Taker orders are held (~160 ms even from Tokyo) while premium makers cancel in 0 ms. LR3 (R-D3 on Lighter) closed at K1 (upper bound −3.89¢). L1 maker, TL1, LF1, CS1 closed. Lighter × Polymarket arb lost live (hedge leg 7.5–9¢ worse). HP1 (1h vs last 15m pair) is the one structural Lighter idea left.
- **Wallets already dissected, skip them:** OhioAI `0x129246be…`, `0x239e726f` (queue edge, ~8 ms race), `0xc387c2a4` (frozen watch), maker `13c621`, the D1 list in `reports/dublin/tables/d1_wallets.md`. Copying a wallet with our delay has never survived out of sample.
- **What survives a second on paper:** only BTC 8 bp R-D3 (+13.5¢ survivors at +1 s, 46% still shown), and the live gap on BTC 2 bp was 10–13¢. That is a post-12-14 item (Part B), not tonight's.

## Part A. Lighter re-review (target: done by 01:00 UTC)
Desk review, then data only where it decides something.
1. Table of every family in the ledger §5 and §4 (one row each): mechanism; what killed it on Polymarket (speed / queue / calibration / fees / capacity); does that cause apply on Lighter binaries? on Lighter perps?; data that would settle it; verdict (`dead on Lighter` / `test` / `needs Tokyo`).
2. For each `test` row that Dublin can answer with public data (Lighter REST candles/trades/funding, Binance, Hyperliquid), run the smallest test that could kill it. Any Lighter idea that needs Tokyo latency or `~/lighter-data` (Tokyo only): write a one-page Tokyo brief in `briefs/tokyo-<id>.md` in the style of `brief-1203-lighter-rd3.md`, don't run it.
3. State plainly: is anything deployable on Lighter now? Expected answer: no on binaries; perps open. Give the number that decides each.

## Part B. Re-test list for the new backend (target: done by 02:00 UTC)
1. Find out what changes on 12-14: search Polymarket's docs, changelog, status page, GitHub (`py-clob-client-v2`), and the developer Discord announcements if public. Specifically: taker delay / matching latency, cancel priority, fees and rebates, order types, API endpoint and signing changes (`associate_trades` is deprecated from 12-14). Quote sources with dates.
2. `reports/dublin/2026-12-08-nex-retest-list.md`: one row per failed family whose cause of death is speed, queue or processing delay (not calibration or capacity). Columns: family, why it died, which backend change would revive it, data needed, exact re-test (script, branch, command), bar, cost in days. Rank by (chance the change revives it) × (size if it does). Must include at least: R-D3 BTC 8 bp (first), R-D3 BTC 4 bp, R3T late tail, PF1, Lighter × Polymarket arb > 4¢, F7i improve-maker with alt-book pulls, join-maker with alt pull (F3), lead-lag fair-value taker, R-D2 late breakout, M2 final-minute tail, one-touch MM. Mark families that died on calibration (no backend change helps) in a short separate list.
3. Day-0 checklist for 12-14: self-test signing, compare `rd3-threshold-arms` tables before/after, measure send→ack on an idle market and at signal time (read-only probe design only; no orders tonight).

## Part C. Wallet scout loop (the main job; from ~02:00 until the stop time)
**Universe:** wallets trading Polymarket **crypto** markets (5m/15m/1h/4h up/down, daily and weekly price/strike markets), 2026-11-14..12-07.
**Sources:** local `updown-act` census first (`act_rec.py`, `mk_wallets.py`, `ld_wallet.py`, `wallet_dissect` on `research/wallet-dissect`), then the current public Data API / leaderboard (check which endpoints are live: the v1 Data API was retired 11-02). Cache everything under `~/overnight-1208/cache/`.

**Rank:** realised P&L net of fees, ≥ 300 trades, ≥ 10 active days, positive in ≥ 60% of days, not explained by one market. Report the top 30. Keep a queue file `scout/queue.csv` (wallet, rank, status, verdict).

**Loop, one wallet at a time (cap 75 min per wallet):**
1. **Profile:** markets, timeframe, side (maker/taker share), entry price and time-left distributions, size, holding to settle or exiting, inventory, reaction to Binance moves (lag from Binance move to their fill), activity by hour. Write 10 lines max.
2. **Hypothesis:** one mechanical rule that reproduces most of their P&L, with what information it uses. If the edge needs < 100 ms reaction or queue priority we can't get, write "speed edge, skip" and move on.
3. **Freeze** `frozen/W<n>_plan.json` (rule, small grid ≤ 24 cells, dev 11-14..11-29, validation 12-01..12-07 excluding anything barred by rule 4, bar).
4. **Replay at Dublin speed:** taker fills at the book ≥ 1,000 ms after the signal with books ≤ 2 s old; maker fills only on a through-print with size cap (`dsim_strict`), with the 1.1–1.4¢ first-second loss showing up, not assumed away. Fees as above.
5. **Bar to earn a shadow:** dev net ≥ +1.0¢/share (or ≥ +0.5¢ for a maker rule with positive 1 s markout), 90% CI lower bound > 0 by window bootstrap, ≥ 150 fills, ≥ 60% days positive; then validation once, same sign, ≥ half the dev edge.
6. Record the verdict, push, next wallet.

**Stop condition:** three shadows running (Part E). If by **06:00 UTC** fewer than three rules passed the bar, fill the remaining slots with the rules with the highest validation lower bound, labelled `SUB-BAR` in the service name and the report. A sub-bar shadow is for learning real fill conditions, not a candidate. Part D's best idea may take one slot if it passed its own bar.

## Part D. Your own edge (interleave with C; ≥ 1 h total)
The evidence says the 5m/15m books price everything public at our speed. Look where pricing is slow, not fast. Pre-register each idea before testing, same rules as C. Start with these, add your own:
1. **Options-implied fair value vs Polymarket longer crypto markets.** Daily/weekly BTC/ETH strike and range markets against the probability implied by Deribit options (public API: surface, forward, smile-correct the digital). Question: is the Polymarket price off by > fees + spread often enough, and does it converge? Not latency-bound. Taker and maker variants.
2. **Directional alpha on perps from the R-D3 signal.** The Binance burst (≥ 8 bp in 500 ms) on BTC/ETH: does it predict continuation over 5 s–5 min on the perp itself, net of Hyperliquid/Lighter taker fees and a 1 s entry delay? Binance data only, from `~/shadow-rec` and public aggTrades. If yes, it's a perp strategy that doesn't need Polymarket's book.
3. **Funding / basis carry, market-neutral:** Hyperliquid vs Lighter vs Binance perp funding on BTC/ETH/SOL; history from public endpoints; net of fees and rebalance cost; capacity.
4. **1h/4h TWAP series:** do not read `~/hourly-rec` (rule 4). Only write the model you'd fit at the 12-16 dev read.
5. Anything else with a reason it isn't already priced. A forecasting model on Polymarket binaries must beat the mid on log-loss out of sample before it's traded on paper.

## Part E. Shadow services (minimal, then hardened)
Each shadow: one Python file + one unit, reading public WS (Polymarket market channel, Binance, Lighter or Hyperliquid as needed), applying the frozen rule, logging every signal and hypothetical order to `~/shadows/<id>/YYYY-MM-DD.jsonl`, with the fill model of Part C step 4, settlement from Gamma/venue, and a `summary.py` that prints the daily table. Copy the structure of the `rd3-paper` arms (`rawbencis/poly-maker`, branch `research/rd3-live`, `research/rd3_live/`) rather than inventing a framework.
- Disk guard (`--min-free-gb 12`), reconnect with backoff, a heartbeat line per minute, logs rotate daily.
- Start: `systemd-run --user --unit=shadow-<id> -p MemoryMax=300M -p CPUQuota=20% -p Restart=always --working-directory=$HOME/overnight-1208 <venv>/bin/python shadow/<id>.py`. If `loginctl show-user $USER -p Linger` is `no`, run them in `tmux -L research` session `shadows`, one window each, and say so (a reboot stops them).
- Test each one in the foreground for 20 min before detaching; report rows/min, reconnects, MB/hour.
- Commit `deploy/shadow-<id>.service` for the operator to install properly, and a `docs/shadows.md` with: what each one tests, the frozen plan, the first read date (≥ 7 full days), the pass bar, how to stop it.

## Output
`reports/dublin/2026-12-08-overnight.md` on `research/overnight-1208`:
1. **First lines:** which shadows run (id, rule, bar status, unit/tmux name), whether anything is deployable on Lighter, the top 3 items for 12-14.
2. Part A table and verdicts. 3. Part B (link the re-test list). 4. Part C: the wallet table (rank, profile line, hypothesis, verdict, numbers) for every wallet looked at. 5. Part D ideas with results. 6. Frozen files, cells looked at, data days read. 7. Disk at start/end, load, deviations from this brief, operator decisions.
Commit code, tests, frozen files, reports; push the branch.
