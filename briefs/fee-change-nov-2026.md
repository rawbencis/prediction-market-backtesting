# Polymarket fee and rebate change, effective 2026-11-20 23:59 UTC

Source: Polymarket docs, "Fee and rebate changes, November 2026" (read 2026-11-19).

## What changes
- **Maker rebates become tiered** on 30-day maker weighted volume, Σ shares × price × (1 − price):
  - under $200k: 0%; $200k–1M: 3%; $1–4M: 7%; $4–10M: 10%; ≥ $10M: 15% of the taker fees our fills generate.
  - Replaces the daily market-wide pools (crypto: 20% of taker fees, ~0.30¢ per filled share for us, confirmed by two payouts).
- **Taker fee coefficients:** BTC 5m and 15m up/down 0.05 (fee = 0.05·p·(1−p) per share, 1.25¢ at 50¢; we have been using 0.07, 1.75¢). All other crypto markets 0.01 (0.25¢ at 50¢). The page doesn't give the previous coefficients for alts; check `fee_rate_bps` in recorded prints.
- Taker rebate tiers below $200k removed.

## What it means for us
- **Our maker rebate goes to zero.** The live bot's weighted volume is ~16k per 30 days, 12× short of Tier 1, and Tier 1 pays ~0.04¢/share.
- **The maker bot then needs its fills to settle ≥ 0 on their own.** Live to 11-19: −1.06¢/share ± 1.58 (`f7i-live-arms.md`).
- **Every taker idea gets cheaper:** −0.5¢/share at 50¢ on BTC 5m/15m; on alt up/down (if they were at 0.07) −1.5¢/share. But the live R-D3 taker probe filled ~11% of attempts at worse prices (`rd3-live-tokyo.md`), so a simulated taker edge needs a live-calibrated fill model.
- Lower taker fees also lower the cost of picking off resting quotes.

## Live-fill cuts (2026-11-19, `bid` and `f7i`, 751 settled fills)
Settled ¢/share by the price of the token bought; errors clustered by window and side:

| | Under 40¢ | 40–60¢ | 60¢ and up |
|---|---|---|---|
| `bid` all | −10.45 ± 3.95 (z −2.6), 1,113 sh | +2.10 ± 3.80 | +11.70 ± 5.96 (z +2.0) |
| `f7i` all | +0.36 ± 5.12 | −2.17 ± 6.59 | −2.63 ± 6.46 |

Found after looking at 34 cells. It did not hold up (next section).

## `bid40` variant: result (2026-11-21) — fails its rule, stopped
`bid`, but never an order on a token priced under 40¢, and no one-side lead limit (`f82a012`). Ran beside `f7i` and `bid` on 11-20, alone from 11-21 ~00:30 UTC.

**Rule set before its data:** keep if, after ≥ 300 fills, settled ¢/share is ≥ 0 with no rebate counted.

**Result at 321 fills (11-20 00:05 → 11-21 08:35 UTC):** settled **−$38.76 on 1,605 shares = −2.42¢/share**. Wins 160 vs 167.8 implied by price. Against the swing of fair bets of this size (± $60.51) that is z −0.6: within luck, but below the bar. **Dropped.**

| Cut | Fills | ¢/share | z vs fair-bet swing |
|---|---|---|---|
| 40–50¢ | 159 | +6.20 | +1.2 |
| 50–60¢ | 105 | −13.86 | −2.2 |
| 60–70¢ | 28 | +0.32 | 0.0 |
| 70¢ and up | 29 | −10.83 | −1.2 |
| First fill of a window | 107 | +0.17 | 0.0 |
| Later fills | 214 | −3.71 | −0.9 |

- Windows: both sides equal 50 (+$18.93); both sides unequal 16 (−$20.79); one side only 41 (−$36.90, 8.9 unhedged shares on average).
- 1 s markout −0.18¢, 5 s −0.58¢.
- **The price-band story did not replicate:** here 50–60¢ and 70¢+ lost and 40–50¢ won, the reverse of the cut that motivated the variant. Band cuts on a few hundred fills are noise. The June–July deep-bid test also showed no price-band effect (`reversal-dip-study.md`).
- **Risk lesson:** with no lead limit the variant carried ~9 unhedged shares in 38% of windows; the swing was ± $60 on 321 fills against a wallet of $20–35. Cash ended at $5.24, the minimum-cash floor, which stopped trading.

## Where the live maker stands (2026-11-21)
- All variants, ~1,260 settled fills since 11-17: roughly −1.4¢/share before rebates, fairly priced at settlement within noise in every cut, never positive in any variant over 300+ fills. The rebate (0.30¢/share) is gone.
- Recommendation recorded: stop live maker trading on BTC 5m; no further deposits until a recorded-data test shows an edge at our speed.
- Open recorded-data questions: bids 2–5¢ below the best bid (`candle_count.py offset`, `653c586`), and buying the side with the run once its price confirms (`candle_count.py confirm`, `3218d3a`).
