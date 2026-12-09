# R-D3 live micro-test from Dublin (2026-12-03 to 12-04): stopped, fills are the losing half of the signals

Companion to `rd3-live-tokyo.md` (live from Tokyo, closed 11-20) and `dublin-retest-findings.md`.

## Verdict (2026-12-04)
**Execution from Dublin works; the edge does not show up in the fills. Stopped by the operator on 12-04, to be revisited when Polymarket's new backend is live (expected 12-14).**
- Two UTC days, both ended at the $20 daily loss cap: **−$19.05** (12-03, $264 notional, 108 fills) and **−$19.79** (12-04, $106 notional by 09:47 UTC). Total **−$38.84**, cash $45.95, nothing open, no halt in either session.
- Day 1: the signals that filled won 44.4%; the signals that did not fill won 58.9%, the paper rate. About 2 standard errors on each of two comparisons. Day 2 split not yet read (`live_vs_paper.py --all`).
- Same direction as Tokyo (12% fills, −21.8¢) and the registered R-D3 read ("the live probe contradicts the fill model").

## Setup
- **Box:** dublin 2 (`ip-172-31-11-210`, eu-west-1c, c7i.large), `rd3-live.service`, role `instanceRole` (read-only on `/rd3-live/*`).
- **Code:** `rawbencis/poly-maker`, branch `research/rd3-live`, ran commit `f7b7871`. Wallet: deposit wallet, signature type 3, funder `0xBf9E…b1AB`.
- **Rule:** unchanged R-D3 (Binance USD-M BTCUSDT ≥ 2 bp in 500 ms, FAK 5 shares at seen ask + 1¢, max 2 per 5m window). Caps: daily loss $20, daily notional $300, open cost $25, min cash $15.
- **Paper before it:** 2026-11-17 → 12-03 on the same box, 7,593 signals; log archived in `~/rd3-live/paper-2026-11/`.

## What had to be fixed before the first order
- **Polymarket Protocol V2.** BTC 5m markets created from 2026-12-01 19:00 UTC (windows from about 12-02 19:00 UTC) have Gamma `version: "v2"` and need orders signed for Exchange V3. A `token_id` order is rejected with `invalid POLY_1271 signature: signature does not match order hash`. SDK `py-clob-client-v2` 1.2.0 signs for Exchange V3 when the id is passed as `position_id` (`f81d143`). **Any other bot that sends `token_id` on new crypto markets has the same rejection.**
- Gamma serves `positionIds` as a real array, the other list fields as JSON strings (`d2311e5`).
- The settle bug (closed markets need `closed=true`) was already fixed on the branch in `b0f74ca`; the box had been running `538f3c8`. Tests added in `8dad405`.
- The open-order listing lags a post by some tens of ms; the self-test now waits for it (`f7b7871`).
- Collateral allowance for Exchange V3 was already set on this wallet. Winners on V2 markets are paid to cash within about a minute of the window end, with no manual claim; the bot books them when Gamma marks the market closed, a few minutes later.

## Day 1 numbers (12-03, 10:31 → 20:19 UTC)
| | Dublin live | Tokyo 11-18..20 | Paper run |
|---|---|---|---|
| Attempts / fills | 215 / 108 (50%) | ~111 / 13 (12%) | every signal |
| Paid vs seen ask | −0.04¢ | −1.4¢ | 0 |
| Send → ack p50 / p90 | 976 / 1,925 ms (fills), 971 / 1,840 ms (no-fills) | 656–859 ms | n/a |
| Still shown in our feed at +250 / +1,000 ms | 89% / 52% | n/a | 74% / 29% |

| Paper value of the live signals (fill at the seen ask, net of fee) | n | Win | ¢/share |
|---|---|---|---|
| All attempts | 215 | 51.6% | +1.97 ± 3.47 |
| Filled | 108 | 44.4% | −4.29 ± 4.44 |
| Not filled | 107 | 58.9% | +8.29 ± 5.08 |
| What the fills actually made | 108 | 44.4% | −4.24 ± 4.45 |

- **Selection gap:** filled minus not filled = −12.6¢/share, about 1.9 standard errors. After the first 2 h it was +1.4¢ (noise).
- **The feed does not show what is takeable:** 87 of 107 no-fills still showed the quote at +250 ms, 30 of 107 at +1,000 ms.
- **Orders are processed about 1 s after sending** at signal time, fills and no-fills alike, against 189 ms for a FAK on an idle market. The paper benchmarks at +100 / +250 ms are the wrong ones.

## Paper log valued at each delay (`live_vs_paper.py --paper`)
Fill at the ask shown at that delay if ≤ limit with ≥ size; fee 0.07 before 11-21, 0.05 after.

| Delay | All 15.8 days: hittable, ¢/share if filled | From 12-02 19:00 UTC (V2, 291 signals) |
|---|---|---|
| 0 ms | 100%, +6.15 ± 0.54 | 100%, +3.68 ± 3.04 |
| +100 ms | 91.1%, +6.37 ± 0.56 | 94.5%, +3.29 ± 3.10 |
| +250 ms | 74.0%, +6.99 ± 0.62 | 85.6%, +3.21 ± 3.10 |
| +500 ms | 51.0%, +7.15 ± 0.74 | 66.0%, +6.44 ± 3.40 |
| +1,000 ms | 28.9%, +5.80 ± 1.00 | 33.3%, +8.88 ± 4.84 |

- In paper, quotes that survive a second are worth as much as the rest, before and after the V2 switch. Live fills, which should be those survivors, made −4.3¢. Paper survivors on V2 minus live fills = 13.2 ± 6.6¢, about 2 standard errors.
- So the shortfall is **selection that the book feed cannot see**, not a change in the market on V2. "Still shown in our feed" is not a fill model.
- Quotes do last longer since the V2 switch (hittable at +250 ms: 74% → 86% in paper, 89% live).

## Other assets, paper only (ETH, SOL, XRP 5m; from 12-03 ~21:30 UTC): no signal value at 2 bp
Same rule on each asset's own Binance symbol (`RD3_ASSET`, commit `e2c4575`), units `rd3-paper-{eth,sol,xrp}` from worktree `~/rd3-alt`, logs in `~/rd3-live-<asset>/`. Fee 0.01·p(1−p).

| 2.1 days to 12-05 23:45 UTC, ~1,227 signals each | Win | ¢/share at the seen ask | Hittable at +250 / +1,000 ms | ¢/share if filled at +1,000 ms |
|---|---|---|---|---|
| ETH | 53.8% | +0.62 ± 1.43 | 60% / 48% | −0.47 ± 1.91 |
| SOL | 55.4% | +0.76 ± 1.40 | 75% / 68% | +1.48 ± 1.67 |
| XRP | 56.2% | +1.27 ± 1.40 | 75% / 65% | +1.06 ± 1.75 |
| BTC paper, 15.8 days, for scale | 59.0% | +6.15 ± 0.54 | 74% / 29% | +5.80 ± 1.00 |

- **All three are within one standard error of zero** at the seen ask and at every delay. Anything above about +3.5¢ is excluded. After 12 h the same rows read +0.56, +1.44 and −1.27 (± 2.9): XRP changed sign, which is what noise looks like.
- **Not a candidate for a live test.** On BTC the live fills came in about 10¢ below the paper value of the signals; a paper value near +1¢ leaves nothing.
- **The trigger is saturated on the alts:** each asset logged exactly the cap of 2 signals in every window (1,231 each). The rule takes the first two 2 bp moves after the window opens and selects nothing. A threshold scaled to each asset's volatility has not been tested (the threshold is hard-coded).
- Alt quotes persist longer than BTC's (65–68% still shown after a second on SOL and XRP).

## Implications
- A taker test on Polymarket needs live fills to be judged: fill rate and price paid converge within about 50 attempts, selection needs a few hundred.
- The venue's ~1 s processing at signal time is the barrier. The new backend is the event that justifies rerunning this exact micro-test: self-test first (signing and endpoints may change), then a paper day, then live at the same caps.
- From 12-14 `associate_trades` is deprecated on order responses; the bot uses it to price a fill that came back "delayed".

## Tools (branch `research/rd3-live`, read-only, stdlib)
- `live_vs_paper.py [--all | --since=…]`: live attempts against their paper value, split by filled / not filled, by UTC day, with window-clustered standard errors.
- `live_vs_paper.py --paper EVENTS RESOLUTIONS [SPLIT_UTC]`: a paper log of any asset valued at each delay; builds the resolutions file from Gamma if missing.
- `live_report.py`: counts, latency, settled P&L by time left.
