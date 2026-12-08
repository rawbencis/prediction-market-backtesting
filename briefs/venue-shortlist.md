# Other venues for the up/down setups: shortlist

**Status (2026-11-11): desk research only, from public trackers, docs and reviews. Nothing measured on our own data yet. Candidates: Lighter (cross-venue against Polymarket), Predict.fun, Hyperliquid HIP-4.**

## Lighter binary options (added 2026-11-11, from Lighter's docs; live API not read yet)

**What it is**
- Up/Down markets on BTC and ETH on Lighter Core, launched 2026-10-19. The docs confirm 15m; 5m is reported by the user and not yet confirmed from the API.
- One order book per market, quoted as the Up price, 0.01–0.99 in 1¢ ticks. Buy = Up; sell = Down at 1 − price. Fully funded in USDC.
- Settles on Chainlink Data Streams: Up if the end price ≥ the start price (a tie goes Up). The operator (Lighter) settles; in exceptional cases a market pays 0.50 to both sides.
- Trading opens ahead of the window (2 hours in the docs' example) and stops at the window end.

**API**
- Same `CreateOrder` / `ModifyOrder` / `CancelOrder` transactions and signing as Lighter perps; `lighter-python` 1.1.8+.
- Limit and market orders; time in force IOC, good-till-time or post-only. Price is an integer 1–99; size has 4 decimals; minimum 5 shares.
- Discovery: `GET https://mainnet.zklighter.elliot.ai/api/v1/events?tag=<asset>-updown-<dur>`. Websocket `bo_market_stats/all`. Positions appear in `bo_positions`.
- Chainlink candles of the underlying at 1 s: `/api/v1/upDownCandles`.

**Fees**
- Maker 0. Taker 1% × P × (1 − P), which is 0.25¢ per share at 50¢. Polymarket's taker fee is 7% × P × (1 − P), or 1.75¢.
- Discounts up to 58% from volume and LIT staking tiers.

**Size**
- About $132K across the first 200 windows, roughly $660 per window (third-party post, first 25 hours). The user reports very low liquidity now.

**Access**
- Terms exclude the US, Canada, the UK and China among others. Lithuania is not named in what was found. Not legal advice.

**Why it differs from the failed Polymarket setups**
- **Cross-venue arb is real in principle.** Same asset, same window and the same oracle family as Polymarket, so Up on one venue plus Down on the other pays exactly $1 if both settle alike. No matching engine enforces a sum ≥ $1 across venues.
- **Hedged maker.** Quote Lighter around Polymarket's mid (fair at mid in every study) and hedge each fill on Polymarket as taker. The one-legged fill that killed the pair makers (−43 to −159 milli) becomes a known hedge cost of about 2.3¢ (Polymarket fee plus half-spread).
- **Lead-lag taker.** The fee is 7× lower than Polymarket's; whether Lighter holds taker orders is not documented.
- **Not applicable:** paired-token gap (single book per market) and the same-token round trip (no flow).
- **Cross-asset pair:** same maths as on Polymarket; correlation adds no expected value.

**Unknowns to measure first**
1. **Settlement agreement.** Lighter outcome vs Polymarket winner per window: feed ID, sampling instant, tie rule.
2. **Lighter book.** Spread, size at best, and flow per window by asset and duration.
3. **Cross-venue gaps.** How often and how large `ask_up(A) + ask_down(B) + fees < 1`, and whether they survive latency.
4. **Taker handling.** Any hold on taker orders, and any standard vs premium account latency difference on binaries.
5. **Capacity.** Bounded by Lighter's flow: at launch about 1,300 shares per window.

## Shortlist (other venues)

| Venue | Crypto price markets | Size | Costs | API and data | Verdict |
|---|---|---|---|---|---|
| **Predict.fun** (BNB Chain) | 5m, 15m, 1h, 1d up/down on BTC, ETH, BNB. Same contract design as Polymarket v1 (CTF exchange). | Whole venue $10.6M/day, $412M/30d (DefiLlama, 7 Nov). Single live windows on its site: BTC 5m $10.7K–$54K, BTC 15m $2.9K, BTC 1d $60K. | Maker 0; taker 0.018%–2% by price; maker rebate 25–30% of the taker fee on up/down markets. | REST `api.predict.fun`; key by Discord ticket; 240 req/min. Telonex sells order-book history from 2026-04-22. | **Test.** |
| **Hyperliquid HIP-4** | Daily binaries on BTC, ETH, SOL, HYPE, settled 06:00 UTC on the HyperCore mark price. No 5m/15m. | $79.5M in the 30 days to 2 Nov, mostly sports. Recurring BTC volume down 93% from its May peak. | About half the spot rate (spot is 0.070% taker / 0.040% maker); no maker rebates. | Same API and account as the existing Hyperliquid systems. | A daily digital, so a volatility edge, not a latency edge. |
| **Kalshi** | 15m up/down on BTC, ETH, SOL, XRP, DOGE, BNB, HYPE, NEAR, ZEC. Settles on a CF Benchmarks 60-second average. | $1M–$2.8M per BTC 15m window. | Taker 0.07 × p(1−p); resting orders free on KXBTC15M. | Public API, full KYC. | Liquid but not minor. Access from Lithuania is unclear (see below). |
| **Limitless** (Base) | 5m BTC up/down (Chainlink), hourly, daily. | About $115K/day for the whole venue (third-party tracker). | About 1% per trade (one review). | Keyless public REST, SDKs. | Too small. |
| **Opinion** (BNB Chain) | No up/down markets found. | $46M/day reported, but volume quality is disputed and trading is down > 90% since January. | Not published per market. | API key by application. | Skip. |
| **Gemini Predictions, Polymarket US, Crypto.com** | 5m/15m BTC and others. | Smaller than Kalshi. | 1.75–2¢ taker. | APIs exist. | US-regulated; assumed closed to EU residents (not checked). |
| **Jupiter Forecast** (Solana) | 15m BTC up/down, Chainlink. | Unknown. | Unknown. | Jupiter Prediction and Swap APIs. | Unknown. |

## Why Predict.fun
- **The existing code ports almost unchanged:** same up/down windows and contract design, and the repo already reads Telonex data.
- **It pays makers:** a 25–30% rebate on up/down markets.
- **Its flow may be less informed:** Binance Wallet's prediction-market quotes come from Predict.fun.
- **Size is about a tenth of Polymarket's** per BTC 5m window.

## Predict.fun unknowns
- **Real flow per window.** A points programme and token may inflate volume.
- **Settlement source for 5m/15m.** One review says Chainlink; one trader claims a low-latency Binance feed.
- **Taker delay.** Whether the exchange holds marketable orders, as Polymarket does.
- **Adverse selection.** Whether one-leg maker fills are as bad as on Polymarket.

## Kalshi access (not legal advice)
- The member agreement names Belgium, Bulgaria, Hungary, Ireland, Italy, Poland, Portugal and France among restricted EU states. Lithuania was not in the lists found.
- ESMA says Kalshi lacks EU authorisation, and nine European gambling regulators have pledged joint action.
- One guide says EU residents cannot use it at all.
- Check the current member agreement before doing anything.
