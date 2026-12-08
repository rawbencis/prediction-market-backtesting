# Lighter binary options (BTC/ETH 15m up/down): venue notes and shadow study

**Status (2026-11-12): interim read on 1.35 days (130 windows per asset). One candidate is frozen for a holdout; everything else fails.**
- **Settlement:** the two venues agreed on all 258 windows.
- **Hedged maker and stale-quote taker:** failing.
- **Cross-venue arb at a 2¢ starting discount:** fails the delay condition on BTC. It's a speed race.
- **Cross-venue arb at a 4¢ starting discount:** positive on both assets and the only candidate left. It was found by looking at this data, so it's frozen and judged only on windows from 2026-11-13 00:00 UTC.
- **Lighter moves as a taker signal on Polymarket:** dropped. Lighter's engine is in Tokyo, so its ~130 ms lead over Polymarket is the Tokyo→London transit; no box location wins it (see "Lighter location", 12 Nov).

## Frozen candidate and holdout (fixed 2026-11-12 18:50 UTC)
- **Config:**
  - start when the pair costs more than 4¢ under $1 after both fees
  - Lighter leg matches 500 ms after the trigger at the trigger price or better
  - Polymarket hedge matches 500 ms after that at its prevailing ask
  - 5 s pause after a fill
  - clip = the smaller of the two displayed sizes, capped at 200 shares
- **Holdout:** windows starting on or after 2026-11-13 00:00 UTC, at least 4 days (through 16 Nov).
- **Pass, on the holdout alone, all of:**
  - 90% range above 0 on both assets at 500 + 500 ms
  - positive on both assets at 1 s + 1 s
  - not mostly from the last 2 minutes of the window
  - settlement agreement still ≥ 99.5%
- **A pass leads to a small live probe with minimum-size orders, not to a strategy.** Only live orders can show whether a displayed Lighter quote is hittable.
- **Run the holdout:**
```
cd ~/lighter-shadow && git pull
python3 lighter_eval.py report --lt ~/lighter-data --pm ~/shadow-rec --since 2026-11-13
```

## Lighter location and the Polymarket taker idea (measured 2026-11-12)
- **Probe:** `lighter_latency.py` on the Tokyo box (read-only), 180 s on perps markets 0 and 1. Clock offset < 1 µs (AWS time sync).
- **Lighter feed delay to the Tokyo box:** order-book `timestamp` median 2.2 ms (p10 1.7); trade `transaction_time` p10 3.5 ms, median 4.8 ms. The ~1.5 s trade tail is the snapshot sent on subscribe.
- **Endpoint:** `mainnet.zklighter.elliot.ai` resolves to a CloudFront edge in Tokyo (nrt20); websocket ping round trip 2.8 ms median. Together with the timestamps: **the matching engine is in AWS Tokyo.**
- **Polymarket's host** resolves to Cloudflare (104.18.x), so its 2.4 ms connection time is the Tokyo edge, not London. Use the ~120 ms measured earlier for Tokyo→London.
- **Idea tested:** buy on Polymarket as taker after a large Lighter move (cheap side, low fee), exit as maker.
- **Why it's dropped:**
  - Corrected for feed delays (Lighter ~2 ms, Polymarket ~120 ms), Lighter leads Polymarket by ~130 ms at the exchanges. That is the Tokyo→London transit: Polymarket makers reprice as soon as Tokyo prices arrive.
  - From Tokyo, our order matches ~175–190 ms after the move. From London, ~170 ms (115 ms for the move to arrive, plus ~5 ms order transit and the 50 ms hold). Both lose to the 130 ms lead, and makers cancel during the hold.
  - Lighter is a second Tokyo price source alongside Binance, so it adds nothing to the Binance lead-lag race. The shadow service already prices the 10–20 ms colocation saving.
- **Side notes:**
  - Polymarket's fee 0.07·p(1−p) is lower per share at cheap prices, but a given BTC move shifts a cheap token less. At 10¢ the edge-to-fee ratio improves only ~1.2× over 50¢.
  - Settlement is fee-free, so a maker exit only locks in the catch-up; it doesn't save fees.
- **Effect on the cross-venue arb:** the Tokyo box is correctly placed for the Lighter leg. Its binding delay is Lighter's taker hold (300 ms standard), not distance.

## Interim read, 2026-11-11 10:30 UTC to 2026-11-12 (1.35 days)

**Settlement (S3)**
- Lighter outcome vs Polymarket winner: 258 of 258 agree. Lighter code 2 = Up, 1 = Down.

**Book (S1)**
- Two-sided 82–83% of the time. Median spread 4¢; ≤ 2¢ for 17–23% of the time.
- Size at best is 30 shares or about 700–800 shares, depending on which maker is on top.

**Flow (S2)**

| | BTC | ETH |
|---|---|---|
| Taker volume per day | $51K | $37K |
| Shares per window | 1,144 | 839 |
| Distinct takers / makers | 81 / 13 | 41 / 11 |
| Taker fees per day | $200 | $157 |

**Who wins, against Polymarket's mid (cents per share)**

| Account | Role | BTC at the trade | BTC 30 s later | ETH at the trade | ETH 30 s later | Share of volume |
|---|---|---|---|---|---|---|
| 712772 | Maker, wide and large | +2.7 | +0.35 | +1.1 | −0.45 | 75% / 63% of maker volume |
| 763239 | Maker, tight, 30 shares | −2.6 | −0.05 | −2.3 | −0.23 | 22% / 34% of maker volume |
| 90843 | Taker | +4.1 | −0.13 | +2.4 | −0.36 | 12% / 30% of taker volume |

- **All makers together:** BTC +1.64 at the trade, +0.97 at 5 s, +0.31 at 30 s, −2.48 at 120 s. ETH −0.12, −0.93, −0.42, −0.42.
- **Reading:**
  - Thirty seconds after a trade, Polymarket's mid has moved to the trade price.
  - So the sniper (90843) profits only if it hedges on Polymarket within about a second.
  - The wide maker's edge fades to about zero.
- **To settlement** the totals are dominated by a few large directional bets. That is noise at this sample size.

**Which book moves first (LL)**
- Correlation of 1 s mid changes peaks with Polymarket 0.25 s behind Lighter, as seen from the Tokyo box.
- It is asymmetric: BTC 0.21 at +1.0 s vs 0.05 at −1.0 s; ETH 0.13 vs 0.05.
- So when the two books disagree by a little, Polymarket's mid is often the stale one.
- Corrected for feed delays (Lighter ~2 ms, Polymarket ~120 ms to the box), the lead at the exchanges is ~130 ms, about the Tokyo→London transit.

**Stale-quote taker (S5): fails**
- Buying Lighter quotes that look cheap against Polymarket's mid:
  - model: +$1,400 to +$3,400/day
  - against Polymarket's mid 30 s later: −$520 to −$1,900/day
  - to settlement: −$2,200 to −$5,000/day

**Hedged maker (S6): fails**
- Quoting Polymarket mid ± h and hedging on Polymarket 300 ms after each fill ($/day, 90% range):

| h | BTC | ETH |
|---|---|---|
| 1¢ | −766 [−982, −589] | −859 [−1,225, −569] |
| 2¢ | −396 [−595, −233] | −559 [−874, −305] |
| 3¢ | −148 [−271, −40] | −306 [−607, −87] |
| 5¢ | +58 [−6, +129] | −51 [−134, +18] |

**Cross-venue taker arb (S4), sequential, hedge capped by Polymarket's displayed size**

Base case, 500 + 500 ms ($/day, 90% range):

| Start discount | BTC ¢/share | BTC $/day | ETH ¢/share | ETH $/day | Fills/day (BTC / ETH) |
|---|---|---|---|---|---|
| > 0¢ | −0.83 | −640 [−895, −373] | −0.51 | −238 [−350, −116] | 1,729 / 1,378 |
| > 2¢ | +0.95 | +208 [+14, +440] | +1.55 | +209 [+102, +317] | 376 / 319 |
| > 4¢ | +4.02 | +353 [+192, +529] | +4.03 | +229 [+139, +328] | 148 / 131 |

By delay (Lighter match + hedge), $/day:

| Delay | BTC > 2¢ | BTC > 4¢ | ETH > 2¢ | ETH > 4¢ |
|---|---|---|---|---|
| 250 + 250 ms | +527 | +522 | +388 | +319 |
| 500 + 500 ms | +208 | +353 | +209 | +229 |
| 500 + 1,000 ms | +51 | +261 | +84 | +166 |
| 1,000 + 500 ms | +89 | +242 | +130 | +167 |
| 1,000 + 1,000 ms | −95 | +113 [−63, +302] | +75 | +151 [+73, +235] |
| 2,000 + 2,000 ms | −485 | −126 | −156 | −35 |

- **The 2–4¢ band loses money:** the > 4¢ total exceeds the > 2¢ total on both assets. The edge is in discounts above 4¢.
- **It's delay-sensitive:** each extra half second costs roughly a third to a half of the profit, and nothing is left at 2 + 2 s.
- **Breakdown of the 4¢ result:**
  - last 2 minutes of the window: about 0 (−$14 and +$1)
  - quotes of ≤ 30 shares: +$44 and +$22
  - a real taker hit the same side within 1 s on 15–20% of fills
  - Polymarket lacked hedge size on 1–4 fills a day
- **Size:** about 8.8K (BTC) and 5.7K (ETH) shares a day, roughly 7% of Lighter's flow; average clip 59 and 43 shares.
- **Reasons not to trust it yet:**
  - The 4¢ threshold was chosen after seeing this data.
  - 1.35 days.
  - The quotes belong mostly to one maker (712772), who may widen or leave.
  - A quote still displayed 500 ms later may not be hittable.
  - Our real delay is unknown: Lighter holds taker orders 300 ms on a standard account (140 ms premium), plus feed and order transit.

**Capacity gate:** flow is above $10K/day per asset, so the venue isn't ruled out on size.

## What it is (Lighter docs)
- Up/Down markets on BTC and ETH on Lighter Core, launched 2026-10-19. Series: 15m and 1h. No 5m.
- One order book per market, quoted as the Up price, 0.01–0.99 in 1¢ ticks. Buy = Up; sell = Down at 1 − price. Fully funded in USDC.
- Settles on Chainlink Data Streams: Up if the end price ≥ the start price (a tie goes Up). Lighter is the operator and settles; in exceptional cases a market pays 0.50 to both sides.
- Chainlink feed ids: BTC `0x0002ee6757e8…d95f`, ETH `0x0002fbf9f58e…5593`.
- Trading opens 2 hours ahead and stops at the window end. Upcoming windows hold only stub orders until they start.
- Terms exclude the US, Canada, the UK and China among others. Lithuania was not named in what was found. Not legal advice.

## API
- Same `CreateOrder` / `ModifyOrder` / `CancelOrder` transactions and signing as Lighter perps; `lighter-python` 1.1.8+.
- Limit and market orders; time in force IOC, good-till-time or post-only. Price is an integer 1–99; size has 4 decimals; minimum 5 shares.
- Discovery: `GET https://mainnet.zklighter.elliot.ai/api/v1/events?tag=btc-updown-15m`.
- Websocket `wss://mainnet.zklighter.elliot.ai/stream` (`?readonly=true` also works): `order_book/{id}` (deltas batched every 50 ms), `trade/{id}` (includes both account ids), `bo_market_stats/all`, `up_down_candle/btc/15m/1s` (the Chainlink feed).
- Timestamps: `order_book` messages carry `timestamp` (ms) and `last_updated_at` (µs); trades carry `timestamp` and `transaction_time`.
- REST limit for standard accounts: 60 requests per minute.

## Fees and order handling
- **Fees:** maker 0; taker 1% × P × (1 − P), which is 0.25¢ per share at 50¢ (Polymarket: 1.75¢). Discounts up to 58% from volume and LIT staking.
- **Fee field:** `taker_fee` in trade messages is the rate on notional in 1e-6 units: (1 − P) × 10,000 at the full rate. Account 90843 pays 0.85%, the 100,000-USDC 14-day volume tier.
- **Taker delay** (account-types page, written for perps; the binary pages give no separate figure):

| Account | Taker orders | Maker orders | Cancel / modify |
|---|---|---|---|
| Standard | 300 ms | 0 ms | 300 ms |
| Premium | 140 ms | 0 ms | 0 ms |

## Shadow study (`lighter_rec.py`, `lighter_eval.py`, branch `research/lighter-shadow`, clone at `~/lighter-shadow`)
- **Recorder:** read-only, no keys; running on EC2 since 2026-11-11 10:30 UTC into `~/lighter-data`. Top 3 levels, trades with account ids, outcomes, Chainlink 1 s candles, BTC/ETH 15m. Polymarket books come from `~/shadow-rec`.
- **Evaluator sections:** S1 book, S2 flow and results by account with markouts, S3 settlement agreement, S4 cross-venue arb (simultaneous, and sequential with a delay grid and breakdowns), S5 stale-quote taker, S6 tighter maker, LL lead-lag. Ranges are 90%, resampling windows. `--since` restricts to later windows.
- **Tests:** 8 pass.
- **Latency probe:** `lighter_latency.py` (not committed; on the box in `~/lighter-shadow`).

## Earlier decision rules and how they stand
- **Cross-venue arb, 2¢ sequential (set 12 Nov):** needed to stay positive at 1 s + 1 s. BTC is −$95/day there, so it fails.
- **Hedged maker:** needed S6 hedged > 0 at some h ≤ 3¢. Failing, with ranges below 0.
- **Capacity gate:** passed.

## Limits
- S4 and S5 fill against displayed size and ignore competition from account 90843 for the same quotes.
- S6 counts only existing flow; tighter quotes may attract more, and queue position at equal prices is ignored.
- Both books are timed on the recorder's clock in Tokyo. Polymarket's book arrives about 120 ms late; Lighter's arrives about 2 ms late (measured 2026-11-12).
- The taker-delay figures are from the perps account page.
