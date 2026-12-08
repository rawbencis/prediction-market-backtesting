# Myriad Markets: venue check for the up/down setups

**Verdict (2026-11-11): not worth building for. The crypto price markets are real and fee-free, but the order books hold cents, so any edge is capped at cents per day.**

Checked live against `https://api-v2.myriadprotocol.com` (public reads, no key) on 2026-11-11 around 00:00 UTC.

## What exists
- **No 5m / 15m up/down markets.** The Crypto topic has 26 open markets in total.
- **Daily strike ladders** (order book, BNB Smart Chain, network 56):
  - "BTC above $X on <date>, 4:59PM UTC?" with 5 strikes for BTC and 5 for ETH, published about 24 h before expiry.
  - Resolution source is Binance BTC/USDT (1m close), settled through a Chainlink oracle address.
  - Maker fee 0, taker fee 0, tick 1¢.
- **Monthly touch ladders:** "Will Bitcoin dip to / reach $X in November?" on the Binance 1m low/high. Taker fee 0.
- **Long-dated order-book markets** carry a taker fee that peaks at 176 bps.
- **AMM markets** show volumes in the tens of millions with fee 0. These look like points-denominated markets, not dollars (not confirmed).

## Size
- **Order book, BTC > $74,000 Nov 11 (id 3938, the at-the-money strike):**
  - best bid 0.45 for 0.127 shares, best ask 0.47 for 0.108 shares
  - each level within 5 ticks holds 0.11–0.27 shares, about $0.06–$0.11
  - beyond that, only stub orders (2 shares at 0.01 and 0.99)
- **Flow, busiest BTC daily on Nov 10 (id 3928):** 31 transactions all day, 30.7 shares in total (counting both sides of each match); largest fill 4.7 shares; total volume $13.60.
- **Volume per daily strike market:** $0–$14. Monthly touch markets: $0–$50 over their first week.
- A Decrypt listing shows $10.49K on one daily BTC strike market in April 2026, so activity has collapsed since then.

## How the earlier setups map
- **Same-token round trip:** no flow to fill resting orders.
- **Paired-token gap:** same mint/merge design as Polymarket. In the snapshot every quoted market has ask_YES + ask_NO = 1 + spread (1.01–1.02). No arb by construction.
- **Cross-asset pair:** BTC and ETH ladders exist, but as absolute strikes with dust-sized books.
- **Spot feed as indicator:**
  - Structurally the best fit: the settlement source is Binance itself (no Chainlink basis), fees are 0, and there is no documented taker delay.
  - But the quotes are model-driven, not stale: the BTC ladder (0.92 / 0.45 / 0.055 at 72k / 74k / 76k) implies the same ~1.8% move-to-expiry on both strike gaps, about 40% annualised.
  - Capacity is ~0.1 share per level.

## If this changes
Worth a re-check only if daily strike markets show ≥ $5k/day volume or ≥ 100 shares at the best level. The check is a single unauthenticated call: `GET /markets?trading_model=ob&topics=Crypto&sort=volume_24h`.
