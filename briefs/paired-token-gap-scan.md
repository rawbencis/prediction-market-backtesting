# Paired-token mispricing (BTC 5m up/down): findings

**Verdict (2026-11-10): no edge. Close it out.** Both the taker arb and the two-sided maker fail the rules fixed before seeing the data.

## Data
- Same cache as the same-token study (`/home/ubuntu/stwf2-cache`): 2026-06-01..07-31, 61 days, 17,304 markets.
- Top-of-book quote proxy, 250 ms latency, 5 shares.
- Code: `rawbencis/prediction-market-backtesting`, branch `research/pair-gap-scan`. `pair_gap_scan.py` scans and reports; `pair_gap_eps.py` drills into taker episodes. 8 synthetic tests pass.

## Results
- **The books are mirrored:** `ask_D == 1 − bid_U` (and vice versa) exactly, 99.98% of the time. So `ask_U + ask_D = 1 + spread`, and the bid-sum gap is just the spread.
- **Bid-sum gap:**
  - mean 11.0 milli (about one tick); ≥ 20 milli 4.6% of the time, ≥ 50 milli 0.8%
  - flat at about 10–11 for minutes 1–4, then widening to about 15.7 near 50¢ in the last minute, as makers pull back
- **Taker arb (fails):**
  - 6,234 raw sub-$1 episodes (0.36 per market). Median duration under 1 ms, p90 3.9 ms; only 2.8% outlast 250 ms.
  - Executable (still there at +250 ms with ≥ 5 shares on both legs): 106 episodes in 86 markets.
  - That's **0.5% of markets** (rule: ≥ 5%) and **$29.6 over 61 days ≈ $0.49/day** at 5 shares (rule: ≥ $2/day).
  - Concentrated: Jun 1–3 alone produced 4,050 of the 6,234 raw episodes and $19.4 of the $29.6. That's 4.7 episodes per market vs ≈ 0.13 per market on the other 58 days, which looks like a recording incident.
  - Visible size is thin: min leg at execution is 6 shares at p10, 37 at the median. Execution also carries non-atomic leg risk.
- **Stale-leg diagnostic (inconclusive, doesn't change the verdict):**
  - The older leg is the "cheap" one only 53% of the time, and ends the episode only 5% of the time. So the simple "the stale leg is the cheap leg" story isn't confirmed.
  - Receipt age can't identify staleness, because a quiet book sends no updates.
  - The top episodes are gross inconsistencies (e.g. the asks summing to 0.37–0.42), mostly late in the market, with the UP leg as the cheap one. The exchange would merge-match those immediately, so at least one displayed quote wasn't live.
- **Two-sided maker (fails):**
  - All 72 configs are negative before the holdout and in the holdout, with every 90% CI fully < 0. The best lost about −$2,274 over 51 days and −$506 over the holdout at 5 shares.
  - Both legs fill in 26–74% of posts.
  - One-leg fills lose 77–198 milli/share, worse with longer TTL. Settling instead of completing doesn't help.
  - Conditioning on a wide gap at posting (30 / 50 / 80+ milli) doesn't help either: wider gaps mean fewer two-leg fills (adverse selection). This also rules out the archived passive-pair "champion" premise (pair cost ≤ 0.92).
- **Mechanism:** pair making is ordinary market-making on one mirrored book. A ~1-tick spread can't cover the adverse selection on one-legged fills, the same failure as the same-token round trip.
- **Flips cross-check:** 52% of markets never flip at 65¢; mean 0.84 flips per market. The "settles with last favourite" figure is tautological as computed here.

## Data-quality flag for other studies
2026-06-01..03 shows a burst of desynced UP/DOWN quotes, about 35× the normal rate. Check whether these days carry disproportionate weight in the same-token or favourite-flip results.

## Limits
- Quote-proxy fills; no queue position and no trade prints.
- An L2 queue model would only make maker fills worse.
- One 61-day regime (Jun–Jul 2026).
