# Wallet `0x13c621…`: a profitable BTC 5m maker (dissection, 2026-11-17)

Source: `act_rec.py fills --asset btc --tf 5 --wallet 0x13c621 --summary` on the Dublin recorder (commit `3970157`), census 2026-11-14 21:41 → 11-17 ~19:30 UTC. Full address `0x13c62167d1c8df2b87dba8feb7abf43710e24048`.

## Result
- 2,717 settled fills, all as maker, buy-only: **+$2,030 on $26,910 (+7.54¢/$)**, win rate 0.536.
- **By market (650): 90% CI +3.21 .. +11.90¢/$.** Markets won 354, lost 296. Best 5 markets +$644, worst 5 −$551, so five markets don't carry it.
- By day: 11-14 (from 21:41) +$125, 11-15 +$1,089, 11-16 +$249, 11-17 +$567.
- **Selection caveat:** the wallet was picked from a 719-wallet ranking on data up to ~13:00 on 11-16, when it showed +13.6¢/$. Only 11-17 is fully out of sample.

## Where the profit is
| Cut | Finding |
|---|---|
| Pairs | Both sides bought in 294 of 650 markets; 43% of shares paired at an average pair cost of 0.996. **Pairs locked +$47; unpaired shares made +$1,983.** The profit is directional. |
| Token price | < 10¢ +$283, 10–25¢ +$419, 25–40¢ +$326, **40–60¢ −$63**, 60–75¢ +$859, 75–90¢ +$76, ≥ 90¢ +$130. |
| Time left | > 180 s +$1,117; 60–180 s +$380; last 60 s +$533. |
| Fill size | median $4.2, p90 $28; median 3 fills per market, max 64. |

## How it fills (state just before each fill)
- **At the best bid in 89% of fills** (2,413); 8% behind it; 3% inside the spread.
- **It joins thick levels.** For fills at the best bid, the level held ≥ 200 shares in 74% of cases, and the fill was under 10% of the level in 79%.
- **Heavy side of the book:** top-of-book imbalance > 0.6 in its favour in 1,233 fills, **+$1,370 (two-thirds of the profit)**. Imbalance −0.6..−0.3: −$146.
- **Rising side:** the BTC 5m book's own mid had moved toward its token by ≥ 0.25¢ in the last second in 65% of fills (+$1,322). The largest alt-book move in the last 500 ms was toward its token in 57% (+$1,523); alts flat −$83.
- **Not a calm trader:** the best prices had changed within 100 ms in 36% of fills (+$1,292) and within 1 s in 87%.
- **Binance:** flat in the prior second in 75% of fills (+$1,246); favourable move +$964; adverse move only 4.7% of fills (−$181). It is rarely filled after an adverse outside move.
- **An alt move against it is not harmful:** 24% of fills followed an alt move ≥ 0.75¢ against its token, and they made +$272.

## What can't be seen from fills
Order placements aren't observable, so two readings fit:
1. **Speed:** it is among the first to join each new best-bid level as the price ticks up, so the level thickens behind it and the first seller fills it. That is the race the F7i live probe lost: our order lands ~190 ms after the trigger, and another order was at our price first in 98% of cases.
2. **Patience:** it posts early and keeps its queue place, choosing the heavy, rising side.

Reading 1 needs speed we don't have before NEX; reading 2 can be copied.

## Consistent earlier evidence
Overnight study 2026-11-17, F3 v2 (join a new level, back-of-queue fills): 1 s markout −0.51¢ unfiltered, **+1.34¢ with own-side imbalance > 0.6** and spread ≥ 2 ticks; settle +2.08¢ with a CI spanning 0 (n 466).

## Next
- Out-of-sample check: the same command with `--days 2026-11-17`.
- Recorded-data test of an "imbalance join" rule at the measured `live` timings (see `f7i-registration.md`): join the best bid on the side with imbalance > 0.6 whose mid rose in the last second; grid over pulls (none / imbalance gone / alt against) and resting time; fills by queue position.
- Live: add an imbalance gate to the F7i bot and run it small, measuring our queue position with the private feed.
