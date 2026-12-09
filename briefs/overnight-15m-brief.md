# Overnight brief: extend the 5m research to 15m markets (issued 2026-11-17 ~22:00 UTC)

Brief given to the Claude session on the Dublin recorder box, following up its 2026-11-17 overnight report (`~/reports/2026-11-17-overnight.md`). Output expected at `~/reports/2026-11-18-15m.md`. Context: `ohioai-own-edge-plan.md`, `f7i-registration.md`, `f7i-live-arms.md`.

## Why 15m
- The live F7i probe failed on speed: orders land ~190 ms after a book move, behind faster makers, and on BTC 5m the top of the book turns over in about a second.
- A 15m book should be slower and carry lower peak load, so the same landing delay may cost less and resting orders may be viable.
- The operator's bar is thin: breakeven before rebates is acceptable, because maker rebates (20% of the taker fee) then pay.

## The brief (as sent)

```
You ran the overnight study of 2026-11-16→17 on this box (report: ~/reports/2026-11-17-overnight.md; code in
~/overnight-wt, branch research/overnight-1116, commit fe49081). Tonight: extend that work from the 5-minute
up/down markets to the 15-minute ones. Read your own report first; everything below builds on it.

GOAL
Find out whether any maker edge exists on Polymarket 15m up/down markets (BTC first, then ETH/SOL/XRP/DOGE) that
survives our real execution speed. The bar is thin on purpose: a rule at breakeven before rebates is useful to us,
because maker rebates (20% of the taker fee, about 0.35c/share at 50c) then pay. A rule that needs to be first in
the queue or to react within 100 ms is not useful, however good it looks.

WHAT WE LEARNED LIVE TODAY (this changes how to judge every idea)
We ran F7i with real 5-share orders from the second Dublin box. Measured on Polymarket's private order feed:
- An order sent when the BTC book moves is placed 190 ms later (p10 106, p90 559). Sent in a calm moment
  (best prices unchanged for 1 s): about 55 ms.
- Cancelling a resting order takes 90 ms after the signal (p90 160). Taker orders are held about 150 ms.
- Another order was already at our price before ours landed in 270 of 276 cases. A new best level is the
  footprint of faster makers, so we are never alone at the front.
- 76% of orders had a pull signal before they even landed. Fills: 1 s markout 0.00c, 5 s +1.6c, settle about flat.
- In paper runs, every reactive pull we tried on BTC 5m ended an at-bid order within about a second
  (two alts moving 1c against: median 0.9 s; best bid two ticks past us: 1.1 s; imbalance at our price
  turning negative: 0.3 s). On 5m, reacting and resting do not fit together.
So the scenario that counts is `live`: book seen +9 ms; order placed +190 ms if triggered by a book move, +55 ms if
sent in a calm moment; cancel effective +90 ms (also show p90 160); taker hold 150 ms; if our price level already
exists when we land, we queue behind all of its displayed size. Report `live` as the primary number everywhere and
your earlier `dublin` scenario beside it, so we can see how much each idea depends on speed.

Three variants are now trading live on BTC 5m with 5 shares (F7i as frozen; `bid` = join the best bid on a new
level and rest up to 60 s with no pull; `vol` = the same, entered only when own-side top-of-book imbalance >= 0.6).
The wallet 0x13c621 (buy-only maker, fills at the best bid on thick levels, most profit with imbalance > 0.6, not
hurt by alt moves against it) is the model for the last two.

HARD RULES (unchanged from last night, plus two)
- No trading, no order_probe, no orders of any kind. Do not read credentials or .env. Do not start, stop or edit
  any service or timer.
- One heavy job at a time, each under: systemd-run --user --scope -q -p MemoryMax=800M -p CPUQuota=80% nice -n 19 ...
  Stream the hour files; never load a day into memory. The recorder must not be starved. Do not run heavy jobs
  between 00:15 and 00:45 UTC (the nightly evals run then).
- Never read R-D3, R-D4 or R-D5 results (~/rd3-res and anything named rd3/rd45).
- Do not run the frozen F7i rules (F7i-B, F7i-A) on BTC 5m data from 2026-11-18 00:00 UTC onward. That data is the
  registered R-D4/R-D5 test. For 5m comparisons, quote your 11-17 report.
- Polymarket data only as signals: books and prints of any up/down market, Gamma, the Chainlink price topics.
  No Binance- or other exchange-triggered analysis on data from 2026-11-15 onward.
- Do not use the Alchemy key. If something needs it, say so in the report and skip it.
- Commit your code locally on a new branch research/overnight-1117 (from research/overnight-1116). Do not push.

DATA SPLIT
Development: 2026-11-14 (from 09:22 UTC) to 2026-11-16. Holdout: 2026-11-17, complete after 00:00 UTC; do not open
it for 15m markets until every rule you intend to test on it is written to frozen/<name>.json and committed.
Four days is about 350 BTC 15m windows, which is thin for settlement P&L. Lean on markouts for power, give
settlement with its interval, and say plainly when a result cannot be told from zero.

PART 1. How fast is the 15m book? (do this first; it decides what is worth testing)
For BTC 15m, and BTC 5m on the development days for comparison:
- spread distribution, size at the best levels, prints per minute and their size, by minutes left in the window;
- how long a best level lasts once it appears; time until the best bid is 1 and 2 ticks past a bid joined at a new
  level; time until top-of-book imbalance >= 0.6 falls below 0;
- how often the pull signals fire: alt 15m books and alt 5m books moving 0.5c / 1c against within 500 ms, on 1, 2
  and 3 alts; and the BTC 5m book moving, as a signal for BTC 15m;
- which book moves first after a shock: BTC 5m or BTC 15m, alts or BTC, and by how many ms (your 5m finding was
  alts first by 150-200 ms). A lead longer than our 190 ms is what we need;
- peak load: messages per second at the busiest moments versus 5m, and the recorder's receive delay then;
- the taker fee and rebate actually charged on 15m (fee bps in the recorded prints, Gamma feeSchedule). Do not
  assume it equals 5m.
State the conclusion in one paragraph: can an order that lands in 190 ms and cancels in 90 ms rest usefully here?

PART 2. Carry the 5m ideas over (same code, 15m markets, `live` and `dublin` scenarios, strict fill model, pess queue)
- F7i-B and F7i-A as frozen, with the alt 15m books as the pull signal; then with the BTC 5m and alt 5m books as
  the pull signal.
- F3 join-maker: join the best bid on a new level. Variants: no pull, rest 60 s (the live `bid` arm); the same
  entered only at imbalance >= 0.6 (the live `vol` arm); with each reactive pull from Part 1 that fires rarely
  enough to allow a rest. Also rest times of 15 s, 60 s, 180 s, and until the last 30 s.
- Imbalance as a maker filter (F5's signal), measured at entry and at fill. They can differ a lot when an order
  rests; show both.
- The fair-value "don't" zones and the favourite/longshot pattern from the census (takers below 20c lose, makers
  at 80c and above earn): do they hold on 15m, as a maker?
- The taker ideas (F1, F5, F6, late breakout) only as a one-table check that fees still kill them on 15m.

PART 3. Ideas that fit a longer window and a slower book (pick by what Part 1 shows; add your own)
a. Sibling books as the signal. A 15m window contains three 5m windows, and in its last five minutes the 15m and
   the concurrent 5m market settle on the same price at the same instant, with different strikes. Test the busier
   book as entry and pull signal for a maker in the slower one, and check whether the two are ever inconsistent by
   more than fees (same expiry: the market with the lower strike cannot have the lower UP price).
b. Alt-triggered entry: send the BTC 15m order when the leading books move, so it lands as the BTC 15m book is
   about to move, instead of after.
c. Resting hedge: after a fill at price p, rest the other side at a price that completes the pair under $1
   (test 0.99, 0.97, 0.95). Completion rate, P&L of completed pairs versus one-leg positions, by minutes left at
   the first fill. Fifteen minutes gives more reversals than five; does that fix what killed the pair maker on 5m?
d. Pair maker with patient legs: both sides quoted, no fast cancel, sizes capped so one side never exceeds the
   other by more than one order. Report one-leg losses and pair gains separately.
e. Calm-moment quoting: enter only when the best prices have been unchanged for 1 s / 3 s (landing in 55 ms, not
   190), re-evaluate every few seconds instead of on every book event.
f. Pre-open queue: is the 15m book open before its window starts, and does an order placed then keep a front
   queue place at 50c that later fills well?
g. Slow mean reversion or momentum of the token mid over 30-120 s inside the window, traded as a maker.
h. The same on ETH/SOL/XRP/DOGE 15m as targets, only for whatever worked on BTC.
i. Who is profitable on BTC 15m? If the census on this box covers 15m, rank wallets (act_rec.py pnl) and run
   fills --summary on the steadiest two makers. If it does not cover 15m, say so.

METHOD (as last night)
- Per-share net against settlement, plus markouts at 1 s, 5 s, 30 s and 60 s (mid markouts only while a two-sided
  book exists and more than 30 s remain; late fills on settlement only).
- 90% intervals by resampling windows and by resampling days. Fills per day. Rebate shown as a separate column,
  never folded into the edge.
- Count every cell you looked at. With many cells, a few will look good by chance; say how many you would expect.
- Keep the placebo checks that worked last night (wrong-sign pull, wrong target).
- Negative results are results. List what you closed and why in one line each.

DELIVERABLE: ~/reports/2026-11-18-15m.md
1. Verdict first, in five lines: is there anything on 15m worth real orders, at `live` speed?
2. Part 1 table (5m beside 15m) and its one-paragraph conclusion.
3. One table per idea: rule, scenario, fills/day, markouts, settle net with interval, development versus holdout.
4. At most two candidates, each with its frozen JSON, proposed pass/kill criteria for a 14-day recorded shadow,
   and a spec for a 5-share live probe (entry, exit, caps) that our live bot could run.
5. What you could not test and what data or measurement would be needed.
If the night runs out, stop after whichever part is complete and write the report for what is done. Part 1 and
the two join-maker variants in Part 2 come before everything else.
```

## Notes
- The recorder box can't measure order latency on 15m (no orders there). If a candidate comes out, a `--latency` run against a 15m market from dublin 2 is the first live step; the F7i bot only trades BTC 5m today.
- Holdout is a single day (11-17), so any candidate still needs its own 14-day shadow with frozen criteria.
- The report's reading goes into `ohioai-own-edge-plan.md` once reviewed.
