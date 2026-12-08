# Cross-asset opposite-direction pairs (5m up/down): findings

**Verdict (2026-11-10): no edge. Close it out.** Every pre-registered gate fails, taker and maker alike.

## Data
- **Settlements:** Polymarket (Gamma) winners for BTC/ETH/SOL/XRP 5m, 17,343 windows each, 2026-06-01..07-31.
- **Underlying:** Binance 1s spot, Apr–Jul 2026, 35,122 windows. It's a proxy: it agrees with the Chainlink-settled winner only 96.5–97.8% of the time, and 51–76% when the 5m move is < 1 bp.
- **Quotes:** 250 ms top-of-book grids, fresh and mirrored books only.
  - BTC–ETH: 17,339 markets, Jun 1–Jul 31.
  - BTC–SOL and ETH–SOL: about 14,070 markets, Jun 1–Jul 19. SOL quotes stop on 07-19, so these two pairs have only 1 holdout day.
  - No XRP quotes.
- **Code:** branch `research/xasset-pair`, `xasset_pair.py`, run via `run_xpair.sh`. 12 tests pass, including a planted-edge world in which every test (S2, S4, S5, S6, S7) detects the edge.

## Results
- **S1 outcomes:**
  - P(same side) 0.78–0.83; BTC–ETH 0.831.
  - The two "split" corners are symmetric: A up/B down ≈ A down/B up ≈ 0.08–0.11.
  - Daily P(same) ranges 0.65–0.91. Correlation is regime-dependent.
- **S2 underlying catch-up (gate: ≥ 20 milli with CI > 0 at |dz| ≥ 1). Fails.**
  - +6 to +11 milli in 5 of 6 pairs; BTC–ETH ≈ 0.
  - Concentrated at t < 180 s (+17 to +31 milli). BTC is the asset pulled toward the others.
  - Out-of-sample log-loss gains about 1e-4.
- **S3 cost distribution:** the cheaper orientation costs ≤ $0.95 after fees 43–48% of the time (63–65% in the last minute), because one asset has already moved.
- **S4 calibration:** fair at mid in every cost bucket (|edge| ≲ 7 milli); −29 to −46 milli net of spread and fees. Early cheap pairs (t 10–90 s) show +7 to +12 milli at mid, consistent with S2.
- **S5 taker strategies: fail.**
  - Pre-registered (5¢ net discount, 5–290 s, hold): BTC–ETH −$804 before the holdout (CI fully < 0) and −$509 in the holdout; BTC–SOL −$1,251; ETH–SOL −$1,029. Excluding Jun 1–3 changes nothing.
  - 36–37% of triggers leave a single unpaired leg.
  - All 128 variants are negative; walk-forward selection and frozen holdout picks are negative.
- **S6 cross-market efficiency: fails.** The other market's price adds nothing beyond a market's own price (|t| ≤ 2.3, out-of-sample gain ≈ 0).
- **S7 two-legged maker: fails.**
  - Pre-registered (mid cost ≤ 950, 10–90 s, TTL 30, trade-through, orphan completed as taker), before / in the holdout:
    - BTC–ETH −$4,110 [−4,520, −3,702] / −$1,254 (excluding Jun 1–3: −$3,919)
    - BTC–SOL −$4,503 / −$77
    - ETH–SOL −$4,331 / −$87
  - All 48 configs are negative both before and in the holdout, in all 3 pairs. The best is about −$1,800.
  - Mechanism:
    - When both legs fill, the pair earns +9 to +21 milli (the spread capture plus catch-up is real).
    - Only one leg fills in 56–68% of posts, and that orphan loses 43–159 milli.
    - Adverse selection dominates, as in the same-asset pair maker.

## Mechanism
- Correlation sets the variance, not the mean.
- A discount to $1 appears only once the pair is already in its losing corner, and Polymarket prices that fairly, including the cross-asset information.
- The small early catch-up is smaller than taker costs (about 11 milli spread plus about 33 milli in fees). As a maker, it is swamped by one-legged fills.

## Limits
- 5m only (15m quotes exist on the box for BTC/ETH/SOL).
- Top-of-book quote proxy: no queue position, no trade prints. A queue model could only make maker results worse.
- Binance proxy for S2.
- One Jun–Jul 2026 regime for market data.
