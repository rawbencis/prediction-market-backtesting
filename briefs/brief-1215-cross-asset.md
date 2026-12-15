# Addendum to `brief-1215-corners.md`: Part 7, cross-asset hedge and relative value (2026-12-15)

Same session, worktree, branch, hard rules, fill models, stop time (**2026-12-15 20:00 UTC**) and report as `brief-1215-corners.md`. This adds **Part 7**. Do not drop what is running. "In parallel" means interleaved: the background recorders keep collecting while you work on this; the one-heavy-job rule still holds.

**New order of work:** Part 1 facts (rewards, 90 min) → **Part 7 (X1, then X2, then X3)** → Part 5 → Part 3 → Part 2 → Part 4 analysis → X4 only if Part 1 says rewards pay. If the day is too short, cut from the end of that list and say what was cut.

## The operator's idea
Books reprice faster on NEX and BTC 5m is one tick wide. Use the correlation between assets (ETH/BTC first) to hedge or to trade one book against another.

## What is already known (do not repeat)
- **`~/briefs/cross-asset-pair-study.md`** (Jun–Jul, branch `research/xasset-pair`, `xasset_pair.py`): P(same side) 0.78–0.83 (BTC–ETH 0.83), 0.65–0.91 by day. A static opposite-direction pair is fairly priced at the mid and lost after costs (176 configs). The other book's price adds nothing beyond a book's own price. A two-legged maker lost on one-legged fills (56–68% of posts). **Correlation sets the variance, not the mean:** a hedge creates no edge by itself. One real effect was found and was then too small for the costs: an **underlying catch-up early in the window** (+1.7 to +3.1¢ at t < 180 s; BTC was the asset pulled toward the others; +0.6 to +1.1¢ overall).
- **Costs have fallen since that study.** It charged 0.07·p(1−p) on every leg and a 1.1¢ spread: about 4.4¢ a pair at 50¢. Now BTC 5m is 0.05 and one tick (about 1.75¢ a leg at 50¢, fee plus half-spread) and the other assets are 0.01 (about 0.25¢ fee plus their half-spread). Measure the half-spreads; do not assume them.
- **Last night:** a Binance BTC move as the trigger for the other assets' books is closed (C12: −0.4 to −2.0¢ by the later book). One Polymarket book as the signal for another is closed (C19). The ETH chase at 6–8 bp (candidate 2) is +3.1¢ by the book 5 s later and −7.9¢ [−17.0, +1.3] at settlement on 84 fills: settlement noise is what stops a decision. Makers on the other assets mark out −0.1 to −0.2¢ at 2–5 s, far less than on BTC.
- Rejected by arithmetic, do not run: hedging a 5-share binary with a perp (near the strike its delta is worth several thousand dollars of notional; the perp fee is ten times the edge).

## X1. Early-window cross-asset catch-up, at today's costs (run first: it has months of data)
The one positive finding of the old study, re-read where it can now clear costs. It is a slow effect (seconds to minutes), so our 260 ms does not matter.
- **Signal** at t ∈ [10, 180] s after the window start, per asset a: z_a = the asset's Binance move since its strike, in units of its own recent volatility (strike = the 60 s TWAP at the start: `~/feeds-rec` `twap60`, or Gamma `priceToBeat` where the feed has a gap; cache it). Cross signal s_a = mean of z over the other four assets − z_a.
- **Rule (single leg):** buy a's Up if s_a ≥ θ, Down if s_a ≤ −θ, at the ask, at most one entry per asset per window, when a's ask is within 35–65¢. **Rule (pair):** the same entry plus the opposite side of the asset with the most extreme z among the others, same window, so the pair is neutral to the common move.
- **Grid (≤ 24 cells):** θ ∈ {0.5, 1.0, 1.5}; t window {10–60, 60–180}; target {BTC, ETH, SOL/XRP/DOGE pooled}; 5m only first; single vs pair reported for every cell, not counted as extra cells.
- **Data:** dev 2026-11-14..11-29, validation 12-01..12-13 (recorded books, real asks, fill model of the brief), both on the old engine with **today's fee schedule** applied to every day (say so); NEX days 12-14.. as a forward read, once, after the validation.
- **Bar:** validation net ≥ +1.0¢/share, 90% low above 0 by window bootstrap (resample windows, all assets of a window together), ≥ 300 fills; then the NEX read must have the same sign. Report the value by the book 30 s later beside settlement.

## X2. Slow-book taker with a fast-book hedge
The cleanest form of the idea: take the leg whose book is slow, hedge the common move with the leg whose book is fast and tight.
- **Entry leg:** the ETH chase of candidate 2 (ETH's own Binance move ≥ 6 and ≥ 8 bp, 10¢ limit, this box's real match time) and, pooled, the same on SOL/XRP/DOGE; plus any cell X1 passes.
- **Hedge leg:** at the same match time, the opposite side on **BTC of the same window** (5m with 5m, 15m with 15m), h shares per entry share.
- **Two versions of every number:**
  1. **Control variate (costs nothing, paper only):** entry P&L minus h × the BTC leg's P&L valued at the BTC mid with no fee. This only narrows the interval. Use it to re-read candidate 2 (both NEX days), candidate 3 (C23) and the C8 4 bp cells: does the settlement interval now exclude zero, and on which side?
  2. **Tradable hedge:** the BTC leg bought at its ask with the 0.05 fee, under the fill model.
- **h:** fit on old-engine days only (the hedge ratio that minimises the variance of the pair's settlement P&L given both prices at entry; also report h = 1 and h = 0.5). Freeze h before any NEX pair number.
- **Report per cell:** mean, standard deviation and 90% interval of settlement P&L per entry share, unhedged / control variate / tradable; the cost of the hedge in ¢; fills a day; capital per pair; mean ÷ standard deviation per day for each version. Also how often the BTC leg cannot be filled at the seen price.
- **Bar:** tradable pair net ≥ +1.0¢ per entry share with the 90% low above 0 on ≥ 100 pairs, **and** a higher mean ÷ standard deviation than the unhedged leg. The control variate has no bar: it is a measurement, and its result goes in the first lines either way.

## X3. Book-against-book dislocation (the "arb" reading)
- For BTC–ETH first, then BTC–SOL and ETH–SOL, same window: convert each Up mid to an implied z (inverse normal). From old-engine days fit the expected implied-z spread given both assets' Binance distances from their strikes, time left and volatility. **Dislocation** = observed spread − expected spread, in ¢ of the cheaper leg.
- **Describe first, old engine against NEX:** how often the dislocation exceeds the pair's all-in cost (both half-spreads and both fees, measured), by 1¢ steps; how long it lasts; whether it closes, and which leg moves to close it. If dislocations above cost + 1¢ last under 300 ms or occur fewer than 20 times a day, close X3 here.
- **Otherwise freeze and test:** buy the cheap leg and the opposite side of the rich leg when the dislocation ≥ cost + θ (θ ∈ {1, 2, 3}¢), under the fill model for both legs (count the pairs where only one leg fills and value the orphan honestly); hold to settlement; also report selling both legs at the bid when the dislocation has closed.
- **Bar:** net ≥ +1.0¢ per pair, 90% low above 0, ≥ 100 pairs; one-legged pairs ≤ 15%.

## X4. Market-neutral quoting with a BTC hedge (only if Part 1 finds that rewards pay on these markets)
Without rewards this loses by arithmetic: a resting fill on ETH/SOL/XRP/DOGE marks out about −0.2¢ and a BTC taker hedge costs about 1.75¢. If rewards pay for resting size, the hedge becomes the inventory control of a reward quote: for the best reward cell of Part 1, add a BTC taker hedge on every fill and report reward − fill loss − hedge cost per day per $1,000, with the inventory swing with and without the hedge. It goes into `docs/rewards-probe.md` as an option; nothing is run live.

## Output
A "Part 7" section in `reports/dublin/2026-12-15-corners.md`, and in the first lines one line per X: open, closed or needs X, with the deciding number. State for each test the days read, the cells looked at and how many would pass by chance. The control-variate re-read of candidates 2 and 3 gets its own line in the first lines.
