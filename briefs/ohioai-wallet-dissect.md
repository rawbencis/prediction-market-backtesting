# OhioAI wallet dissection (0x1292…e5a6)

**Verdict (2026-11-14):** OhioAI's money machine is a **Binance→Polymarket lead-lag taker**: it buys the side BTC spot has just moved toward, mid-window, before the book reprices.
- It switched from maker to taker in September, right after Polymarket reportedly cut the taker hold from 250 to 50 ms (2026-08-17).
- That taker strategy made about $43k of its $58k, at +6.6¢/$ net of fees.
- This is the edge our June–July lead-lag study could not reach under the 250 ms hold, and that our live shadow recorder is set up to measure at today's 50 ms.

## Data
- Polymarket Data API v2 (v1 now returns 410):
  - `/v2/activity`: 99,375 rows, 2026-04-17..11-13 (TRADE 71,736, REDEEM 27,429, MAKER_REBATE 125, TAKER_REBATE 73, REWARD 12).
  - `/v2/trades` with `taker_only=true`: 33,315 rows.
  - `/v2/user-pnl` with `interval=max fidelity=1d`.
- Winners for 21,157 of 21,158 markets (stwf2 settlements, then Gamma).
- `usdc_size` on a BUY includes the taker fee, so fee > 0 marks a taker fill. This matches the `taker_only` feed exactly (46.4% of fills either way).
- Binance spot BTCUSDT 1 s klines (data.binance.vision); 2026-11-13 was not yet published.
- Code: `rawbencis/prediction-market-backtesting`, branch `research/wallet-dissect` (`wallet_dissect.py`: probe / fetch / settle / report / rule). Output in `~/ohioai`, `~/ohioai/rule_taker.txt`.

## Reconciliation
- Our rebuilt settled PnL is **$52,107**; Polymarket's `realized_pnl` is **$52,007** (0.2% apart).
- Economic PnL including rebates is **$57,848**:
  - fees paid −$20,801
  - maker rebate +$1,608
  - taker rebate +$4,146
  - rewards +$96
- The profile's "+$71.1K" is closest to `trade_pnl` ($72.8k), which is before fees.

## Three phases
| Months | Style | Markets/mo | Volume/mo | Fees/mo | Net ¢/$ | Realized PnL/mo |
|---|---|---|---|---|---|---|
| Apr–Jun | maker (taker < 1%), few large markets (~$1.1k each) | 180–280 | $210–340k | ~$0 | +1.0 | $2.1–3.3k |
| Jul–Aug | maker, ~110 markets/day at ~$30 each; maker rebates ~$600–700/mo | 3,270–3,520 | ~$100k | ~$0 | −2.3 / +1.6 | −$1.9k / +$0.8k |
| Sep–Nov | **taker 85–100%** | 2,670–6,360 | $168–328k | $4.4–9.6k | **+5.2 to +7.3** | $12.0k / **$23.9k** / $9.1k (Nov 1–13) |

- Sep–Nov gives about $50k of the $58k total. Taker rebates add $0.8–1.7k/month.
- Small alt-coin books (XRP, BNB, DOGE, ETH-15m): last-30 s buys at 90–100¢, all markets positive. A minor certainty-snipe sideline.

## The maker phase confirms our backtests (book join, Jun–Jul, 2,484 markets, 11,078 fills)
- Polymarket's block timestamp lags the book by **about 3 s**: fill prices match the bid/ask best at t − 3/4 s.
- Fills at the best bid settled at **−31.8 milli/share**, against about −30 in our `touch` model. Fills below the bid settled at +9.4. July as a whole lost 2.3¢/$.

## Taker phase vs Binance 1 s spot (Sep 1 – Nov 13, BTC; 32,385 taker fills, $656k, +$43.2k, +6.59¢/$ net)
- **Not last-second sniping.**
  - Time left at the fill (p10–p90): 69–276 s. Almost nothing in the last 30 s.
  - Net ¢/$ by time left: 30–60 s +24.2; 60–120 s +7.7; 120–300 s +3.6.
- **Any price.**
  - Price paid (p10–p90): 24–73¢, median 51¢.
  - In every price bucket from 20 to 95¢, the win rate beats the price paid by about 2–5 points (e.g. 50–60¢: wins 58.7% at an average 54.8¢).
- **The trigger is a spot move toward the side bought.**
  - 70% of taker fills had positive Binance 5 s momentum toward the side, measured at block time − 3 s.
  - Net ¢/$ by 5 s momentum toward the side:

| 5 s momentum toward side (bp) | Fills | $ | Net ¢/$ |
|---|---|---|---|
| < −2 | 583 | 9k | −10 to −17 |
| −2..0 | 4,001 | 80k | −0.6 |
| 0..2 | 21,020 | 404k | +2.8 |
| 2..5 | 5,774 | 136k | **+16.0** |
| 5..10 | 920 | 25k | **+45.3** |
| > 10 | 87 | 2.5k | +13.2 |

  - About 77% of the profit (~$33k) comes from fills after a ≥ 2 bp move toward the side.
- **Reaction time.** The spot-implied fair value of the side bought, minus the price paid, by assumed delay before block time:

| Delay before block time | 0 s | 1 s | 2 s | 3 s | 4 s | 5 s | 6 s |
|---|---|---|---|---|---|---|---|
| Fair − price | +2.1¢ | +1.7¢ | +1.1¢ | −0.4¢ | −4.9¢ | −8.0¢ | −8.5¢ |

  - Spot was against the side 4–6 s before block time, and in favour 0–2 s before. With block time ≈ match + ~2–3 s, the wallet fires within about a second of the move.
  - Block timestamps are whole seconds, so this data can't pin sub-second latency.
- **Caveat:** the simple spot fair value p = N(ln(S/S0)/(σ√τ)) is badly calibrated: fair 0.0–0.1 wins 26%, fair 0.9 wins 79%. So the z and fair-minus-price buckets are indicative only. Momentum and lag sensitivity don't depend on that calibration.

## Implications
- **The edge exists today at the 50 ms hold, and someone is harvesting about $20–25k/month from it.** That's a strong prior for our lead-lag shadow (frozen k = 0.65, θ = 0.08, `tokyo` and `colo-X`, data from 2026-11-13).
- **Remaining question: can we be fast enough?**
  - The shadow recorder captures top of book but not trade prints. Adding Polymarket `last_trade_price` capture (it carries `transaction_hash`) would match OhioAI's fills to the millisecond, giving its true reaction time from the Binance move and the queue we would race.
- **Candidate second rule for the shadow** (register before reading; for now only described from OhioAI's fills):
  - Binance 5 s move ≥ 2 bp toward a side, 30–300 s left, ask 20–80¢, FAK at ask + cap.
