# OhioAI dossier review (2026-11-27, closed 11-28)

Review of the external "OhioAI Polymarket Reverse-Engineering Dossier" (snapshot block 98050135) against Polymarket's API, the changelog, our own dissection (`ohioai-wallet-dissect.md`, 11-13), the Dublin report of 11-24 (`reports/dublin/2026-11-24-dublin.md`, D2) and the M2 study run on Dublin on 11-27 (`reports/dublin/2026-11-27-m2-tail.md`, branch `research/m2-tail`, commit `85dda9f`). The dossier's fill-level tables (984 markets, 12 tapes, parent orders) were not recomputed; they were checked for internal consistency only.

**Correction (11-27).** The first version of this review called the final-minute TWAP trade "untested with the right reference". That was wrong: D2 of 11-24 had already built the TWAP-aware fair value and tested the final minute on the favourite side.

## Verdict
- **Accounting: correct.** **Mechanism story: half right.** **Blueprint: nothing to take forward.**
- Module 1 (impulse taker) is our R-D1 / R-D3 / lead-lag family. Nothing in the dossier changes that verdict.
- Module 2 (late tail buys) was real money for OhioAI, mostly in October, but it is **not** a TWAP fair-value trade and a TWAP-aware value does not select it. **M2 closed 11-27: no cell frozen, no holdout.**

## M2 result (Dublin, 11-27)
**OhioAI's own late buys (≥ 240 s elapsed, BTC 5m, 2026-08-14 → 11-27; 3,807 fills, 2,017 windows)**
- All late buys: staked $77.1k, paid $93.0k, ROI +20.6% [+10.3, +31.6]; without the 3 largest wins +12.4% [+5.4, +20.2].
- Tail buys (≤ 30¢): staked $16.8k, paid $29.6k, ROI +75.9% [+32, +125]; without the 3 largest wins +38.5% [+8.6, +72.5]. So the profit is not only the three jackpots, and the stop rule did not close the study.
- By month, tail without top 3: September −100% (35 fills), **October +47% [+7, +94]**, **November −6% [−27, +17]**. Recorded days 11-14..27: −15% [−38, +9].
- By seconds left (lifetime, tail, without top 3): 60–40 s +18% [−2, +40]; 40–20 s +33% [−28, +109]; 20–5 s −88%.

**What the tail buys are (recorded days, 293 tail fills)**
- **Not cheap by the TWAP-aware value:** 248 of 286 are priced above it (mean price 16.1¢, value 7.9¢). They won 20.2%, close to the price. Brier: price 0.155, value 0.166.
- **They chase a rising underdog inside a burst:** in 92% of tail taker buys the ask 1 s earlier was at or below the price paid, by a median 6.0¢; every one had another taker on the token within ± 1 s (mean ~20 taker rows, ~1,060 shares).
- The levels taken had mostly been resting (69% ≥ 2 s). Strike gap and side separate nothing beyond noise.
- So "Module 2" is the same impulse behaviour as Module 1, late in the window, on cheap tokens.

**Tail side of the final minute (M2-1; BTC 5m, BTC 15m, ETH 5m; dev 11-14..23; 243 cells)**
- No cell meets the freeze rule. The only t ≥ 2.5 cells (2, BTC 15m) have 3 filled windows each.
- Of 81 unsplit cells, 7 have |t| ≥ 2 and 6 of those are negative.
- Where the model disagrees most with the book (gap ≥ 20¢) it says ~50% and those sides win 14–17%. As on the favourite side in D2-2, the book is right.
- Caveat on the model: it is wrong in both directions (it also under-prices at gap < −5¢: 8–9¢ against a 15–16% win rate). Likely cause: volatility from 30 min of 1 s returns is too low for the last seconds. A better model is not a lead by itself; the book already prices what it would add.
- Power: BTC 5m and ETH 5m could detect ~4–6¢ at best; BTC 15m ~12¢.

## Confirmed in the dossier
| Claim | Check |
|---|---|
| Lifetime P&L, rebates, biggest win, Platinum tier, wV $2,609,805 | Match `/v2/user-stats` and Gamma profile on 11-27 (rebates to the cent; trade_pnl $91,775 at block 98052535 vs $91,853 in the dossier) |
| Tables reconcile | Monthly rows sum to the lifetime totals; price-band rows reproduce gross = shares × (win rate − price); fees sum to $3,245; Sharpe 9.64 = 351.49 / 696.33 × √365 |
| Regime history | Matches our 11-13 dissection (Sep / Oct realized $12.8k / $23.9k) |
| Protocol dates | Changelog: 30 s TWAP on 5m from Aug 7, 60 s from Aug 14; taker delay 50 ms Aug 17, 150 ms Sep 4; Nov 20 fees 0.05 (BTC 5m/15m) / 0.01 (other crypto), Platinum 25% |
| Fair-value maths | τ_eff = 260 − t before the window; inside it σ_A = S·σ·(r/60)·√(r/3). Both correct, and the same model as our D2 |
| Strike = 60 s TWAP at the start second | Not new: we pinned it on 11-15 (83 of 83 windows on `twap60`) |
| Late tail buys were profitable | Yes, lifetime and beyond the three jackpots (M2 above). The dossier's 214-fill sample did not show it; the lifetime record does |

## Does not hold, or is weaker than stated
1. **"Lifts stale asks before makers reprice."** Block timestamps are whole seconds; the aligned Binance move is concurrent with the match. Its own tape: bought side already +3–4¢ in the prior second, taker fill 0.96¢ worse than the same-second median print. That is one of several bots hitting in the same second, and not the first. M2 shows the same on the late tail buys.
2. **Markouts don't show taker profit.** +1.62¢ at 3 s, −0.37¢ at 30 s, against a 1.25¢ fee at 50¢. n = 300 from 12 tapes, print-based reference. The evidence for profit is the settled P&L: +$4.03/market net, sd $39.79, t ≈ 3.2 over 83 hours.
3. **"Faster feed" inference** (fires on 10.8% of flat Binance seconds): no unconditional firing rate given.
4. **Underdog vs favourite asymmetry.** 83 hours, post-hoc split; every favourite band |t| < 1.2. Our Sep 1 – Nov 13 data had every 20–95¢ bucket winning 2–5 points over price.
5. **"Underdogs are structurally underpriced by 2–3¢."** D2-b shows the opposite at the book level: longshots ~3.5¢ rich at the mid; census takers under 20¢ lose −23.6¢/$.
6. **"60-second TWAP mispricing engine."** Not reproduced: its tail buys are priced above the TWAP-aware value, and that value does not pick winners against the book (M2).
7. **Jackpot #1 is misdescribed.** With the dossier's own numbers, projected final TWAP at t = 277 s was $3.76 above the strike (Down ≈ 20–30%, not locked in).
8. **Phase 4 "10× scaling" added no money.** Realized ≈ $700/day Nov 1–13 vs ≈ $550/day Nov 14–27, on 3–7× the fills. Gross edge fell from 10.3% to ~3.9% of notional. Rebates are 24–28% of recent economic P&L.
9. **Rebates don't transfer.** A small replica is below every tier. Pre-rebate edge now: 1.7–2.1% of notional. OhioAI's wV does not reconcile with the published formula; unresolved.
10. **Sharpe 9.64** is on active days across four regimes. Not a forward number.
11. **Blueprint upgrades:** skip favourites → rests on (4); alts at 0.01 → our alt taker at the new fees was 0 of 97 cells; maker-heavy → our live makers −1.4¢/share, and OhioAI's "maker" fills are remainders of marketable orders.

One execution detail worth keeping: marketable limit with a 2–5 s TTL instead of FAK (R-D3 live filled 13 of 196 FAKs).

## Portability
| Venue | Module 1 (impulse taker) | Late tail buys / TWAP value | Verdict |
|---|---|---|---|
| Polymarket BTC 5m (alts, 15m) | Closed at our speed (R-D1, R-D3, lead-lag). Reopen only if NEX changes the taker hold | **Closed** (D2-2 favourite side, M2 tail side) | Nothing to take forward |
| Kalshi KXBTC15M | Unknown; 0.07 fee rounded up per order, no rebate | Same payoff shape, $2–4M per window; no evidence either way | The only venue with size. **Access blocks it** (Italy on the restricted list per third-party summaries; check the member agreement for the trading entity) |
| Lighter 15m / 1h | Stale-quote taker already failed (S5); 300 ms hold; a sniper (90843) is there | Not tested; no reason to after M2 | L1 (fast-pull maker) remains the right way to use Lighter |
| Pascal | No crypto price markets found; 50 ms rounds, cancels first | Nothing to price against | Not applicable (see `brief-1127-pascal-lighter.md`) |

PolyBolt stays parked. Note the changelog: from Nov 30 PolyBolt subscriptions need an explicit provider, and Chainlink-served ones (TWAP included) a Chainlink API key.

## Sources
- Dossier PDF (uploaded 2026-11-27)
- `reports/dublin/2026-11-27-m2-tail.md` and `2026-11-27-m2-grid.md`, branch `research/m2-tail`; brief `brief-1127-m2-tail.md`
- `reports/dublin/2026-11-24-dublin.md` and `docs/box-dublin.md`, branch `research/dublin-1125`
- https://gamma-api.polymarket.com/public-profile?address=0x129246beaac356e104c397f0985c11b7469be5a6
- https://data-api.polymarket.com/v2/user-stats?user=0x129246beaac356e104c397f0985c11b7469be5a6
- https://docs.polymarket.com/changelog/predictions
- https://docs.polymarket.com/programs/fee-and-rebate-changes-november-2026
- https://docs.polymarket.com/programs/taker-rebates
- Kalshi KXBTC15M market pages and help centre (settlement rule); third-party fee and restricted-country summaries (not checked against the member agreement)
