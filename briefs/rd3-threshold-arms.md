# R-D3 threshold arms, paper (2026-12-05 to 12-07): a selective trigger has paper value on every asset; only BTC keeps it at one second

Follows `rd3-live-dublin.md`. Paper only, dublin 2, units `rd3-paper-<asset>-{4,8}bp` from worktree `~/rd3-alt` at `52c3c24` (`RD3_ASSET`, `RD3_MOVE_BP`), logs in `~/rd3-live-<asset>-<bp>bp/`. Same R-D3 rule with the trigger raised from 2 bp to 4 or 8 bp in 500 ms on the asset's own Binance USD-M symbol. Read with `live_vs_paper.py --paper`. Fee 0.05·p(1−p) on BTC, 0.01 on the others.

## Read on 2026-12-07 ~21:15 UTC (1.9 days for 4 / 8 bp, 4.0 days for the 2 bp alt arms)

"Signals/day" counts paper entries, after the filters.

| Arm | Signals/day | Win | ¢/share at the seen ask | Still shown at +1 s | ¢/share if filled at +1 s | ¢ per signal at +1 s |
|---|---|---|---|---|---|---|
| BTC 4 bp | 499 | 59.2% | +3.98 ± 1.56 | 39% | +5.62 ± 2.33 | +2.20 |
| BTC 8 bp | 198 | 69.1% | +9.22 ± 2.29 | 46% | +13.47 ± 3.60 | +6.23 |
| ETH 2 bp | 581 | 54.3% | +0.96 ± 1.03 | 46% | −0.36 ± 1.46 | −0.16 |
| ETH 4 bp | 455 | 62.1% | +6.61 ± 1.66 | 28% | +1.32 ± 3.08 | +0.36 |
| ETH 8 bp | 136 | 72.2% | +13.89 ± 2.62 | 14% | +9.65 ± 6.48 | +1.38 |
| SOL 2 bp | 581 | 54.9% | −0.17 ± 1.02 | 68% | −0.11 ± 1.24 | −0.07 |
| SOL 4 bp | 546 | 59.5% | +4.00 ± 1.53 | 58% | +0.50 ± 2.00 | +0.29 |
| SOL 8 bp | 216 | 65.4% | +7.45 ± 2.30 | 34% | +3.40 ± 4.14 | +1.15 |
| XRP 2 bp | 582 | 55.4% | +0.01 ± 1.00 | 63% | −1.23 ± 1.28 | −0.77 |
| XRP 4 bp | 481 | 60.4% | +2.83 ± 1.45 | 51% | +1.94 ± 2.09 | +0.98 |
| XRP 8 bp | 117 | 63.1% | +6.22 ± 2.93 | 28% | +0.36 ± 5.63 | +0.10 |

## What it says
- **The signal is real on paper once it is selective.** At the seen ask the value rises with the threshold on all four assets (about 0 at 2 bp on the alts, +3 to +7¢ at 4 bp, +6 to +14¢ at 8 bp). ETH 8 bp is 5.3 standard errors, BTC 8 bp 4.0. Eight arms moving the same way is not a multiple-comparison accident.
- **2 bp on the alts is closed:** 4 days, ±1.0¢, all three at zero. The cap of 2 per window is reached in every window. The three 2 bp arms were stopped on 12-07.
- **On the alts the value is gone by the time a live order is processed.** Live orders are acknowledged about 1 s after sending. At +1 s the alt arms are worth +0.1 to +1.4¢ per signal, none distinguishable from zero, and the paper itself shows the selection: ETH 4 bp survivors fall from +6.6¢ to +1.3¢, SOL 4 bp from +4.0¢ to +0.5¢.
- **BTC is the only asset whose paper value survives a second:** 8 bp survivors +13.5 ± 3.6¢ with 46% still shown. That is the same shape as the BTC 2 bp paper (survivors +5.8¢) which the live test contradicted: live fills made −4.3¢, a gap of about 10 to 13¢, because "still shown in our feed" is not a fill model. With the same gap, BTC 8 bp live would be near zero to slightly positive. Unknown until tested live.

## What happens to every raw signal (12-07 21:24 UTC)
| Arm | Raw signals | Paper entry | No book | Ask outside 10–90¢ | Window cap | Too late / too small |
|---|---|---|---|---|---|---|
| BTC 4 bp | 6,616 | 14% | 12% | 29% | 36% | 9% |
| BTC 8 bp | 1,219 | 31% | 18% | 29% | 14% | 8% |
| ETH 4 bp | 4,991 | 17% | 13% | 31% | 31% | 8% |
| ETH 8 bp | 809 | 32% | 20% | 32% | 9% | 6% |
| SOL 4 bp | 8,598 | 12% | 9% | 27% | 43% | 9% |
| SOL 8 bp | 1,269 | 32% | 14% | 29% | 16% | 9% |
| XRP 4 bp | 4,900 | 19% | 10% | 28% | 35% | 8% |
| XRP 8 bp | 572 | 39% | 16% | 33% | 5% | 7% |

- **The box kept up:** 0 `backlog` skips on every arm, load 0.45 on two cores.
- **8 bp is selective, 4 bp is not yet:** at 4 bp the cap of two per window still removes a third of the signals; at 8 bp it removes 5–16%.
- **`no_book` grows with the move:** 9–13% at 4 bp, 14–20% at 8 bp, about 5% in the live 2 bp run. It means no ask on the favoured side or a book more than 5 s old, so the bigger the move, the more often there is nothing to hit or the feed is stale. Those signals are not in the table above.
- About 30% of signals arrive with the favoured side already above 90¢.

## Caveats
- 1.9 days, including a weekend.
- Paper cannot show which signals a live order would get, and cannot tell a quote that is really there from one the feed has not yet removed.

## Next
- Keep the 4 / 8 bp arms running to the backend change (expected 12-14) as the before-and-after baseline.
- After the change: self-test, compare these tables before and after, then BTC 8 bp is the first candidate for a live micro-test at 5 shares (about 200 paper entries a day, so a cheaper test per day than 2 bp).
