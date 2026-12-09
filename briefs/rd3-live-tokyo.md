# R-D3 live probe from Tokyo (2026-11-18 to 11-20): closed, taker version doesn't work live

Companion to `dublin-retest-findings.md` (the R-D3 registration and interim shadow result).

## Verdict (2026-11-20)
**R-D3 as a taker does not survive live trading.** Across all sessions: **~111 attempts, 13 fills (~12%), all settled, −$22.96 in total**. The simulation assumed ~75–87% fills at about +3.7¢/share.
- Fills are rare, and the ones that happen are the bad ones: on average they filled **1.4¢ below the ask we saw**, so the price had already moved against our signal. That is adverse selection.
- Live stopped. The registered R-D3 shadow keeps running to its day-14 read (~11-29) only as a record. Its simulated fills are not achievable.

## Setup
- **Box:** Tokyo (ap-northeast-1), the box that also runs Octopus and poly-maker. The bot is `poly-maker` branch `research/rd3-live`, in a separate checkout at `~/rd3-repo`. The service is `rd3-live` with drop-in `tokyo.conf`: SSM `/rd3-tokyo/`, `RD3_MIN_CASH=75`, `Nice=0`.
- **Wallet:** the shared deposit wallet `0xdf45…299c2` (signer `0xbC8a…b54C`, type 3), shared with Octopus and poly-maker (`LIVE_SHARED_WALLET=1`).
  - Octopus stopped copying 5m markets: `OCTOPUS_SKIP_5M=1`, PR #73, release `3fe5073280f4`.
  - `octopus-mirror` and `-candidate` are disabled; `octopus-capacity-shadow` is stopped.
  - R-D3 halts only on open orders in the BTC 5m markets it trades.
- **Rule:** the R-D3 rule, 5 shares, FAK at seen ask + 1¢. Live caps: 2 entries per window, $25 open, $20 daily loss, $300 daily notional.
- **Self-test passed.** FAK round trip from Tokyo on an idle market: 425 ms (dublin 2: 188 ms).
- **Paper hour:** 23 signals. Quote visible at ≤ limit with ≥ 5 shares in the Tokyo book feed: +100 ms 91%, +250 ms 83%, +500 ms 74%, +1 s 61%.

## Session 1, 2026-11-18 13:41–15:20 UTC (halt: price-improvement bug)
- **Attempts 21: 2 filled, 19 FAK "no orders found to match". Fill rate ~10%,** against 74% simulated for `tokyo` and ~75% in the paper hour. That's far outside chance (P ≈ 1e-10 if 74% were true).
- **Both fills lost:**

| Window | Side | Shares | Price | P&L (net of fee) |
|---|---|---|---|---|
| 15:15 | Up | 5 | 0.34 | −$1.78 |
| 15:20 | Up | 5.07 | 0.68 | −$3.53 |

- **Send → ack:** p50 656 ms, p90 1.1 s, max 2.0 s. Idle market: 425 ms.
- **No-fills with the quote still visible in our feed** at +250/+500/+1000 ms: **9 of 19 visible at all three**, and 13 of 19 visible at +500 ms. **Visible liquidity was not takeable by our held taker order.** Likely mechanism: makers pull or replace their quotes during the ~150 ms hold, which delays only takers.
- **Polymarket websocket from Tokyo:** 39 disconnects in 3.8 h, which caused `no_book` skips.

## Session 2, 2026-11-18 18:11–22:05 UTC (halt: wedged HTTP/2 connection)
- One more fill, also a loss: realized for the day −$8.24 on $8.24 notional (3 of 3 fills lost everything).
- At 22:05 UTC an order got a network error and was halted as `ambiguous_submission`. The reconcile showed **0 trades**: it never landed.
- **Cause:** the bot's kept-forever HTTP/2 connection wedged, around the 11-18 CLOB maintenance. Every request on it timed out for 20+ min. Meanwhile Octopus on the same box saw 0 timeouts, and fresh connections answered in 0.27 s. The box was idle (load 0.6 on 2 cores).
- Also seen: Polymarket websocket closes with `1013 slow consumer: send buffer full`.

## Session 3, 2026-11-19 23:35 UTC to 11-20 ~10:00 UTC (stopped)
- 10.4 h: **90 attempts, 10 fills (11%), all 10 settled: −$14.72 on 67 shares = −21.8¢/share** (net of fees). All fills were in the 120–300 s bucket.
- **Paid vs seen ask: −1.4¢/share on average.** We filled only when the ask had dropped, i.e. the market had moved against the signal.
- Send → ack: p50 859 ms, p90 2.1 s, max 4.0 s.
- Skips: 456 ask band, 431 window cap, 198 no book, 169 time left, **475 low cash**. The shared wallet fell below the $75 floor (cash $73.93), so R-D3 was idle at the end anyway.

## Bot bugs found live (all fixed, branch `research/rd3-live`)
- **`7da372b`, price improvement:** a BUY spends size × limit, so a better price returns more shares (5.07 at 0.68 for a 5 @ 0.69 order). The fill is now bounded by cost, not share count.
- **`b0f74ca`, settlement:** Gamma's `/markets?slug=` **omits closed markets** unless `&closed=true` is asked, so `resolution()` never saw a closed window and no fill could settle. The lookup now retries with `closed=true` and keeps only the exact slug.
- **`5c81bb8`, wedged connection:** any keepalive failure blocks new orders (`http_unhealthy`), and two in a row rebuild the HTTP pool (`http_reset`). No resets were needed in session 3.

## Implications
- Taker strategies that rely on stale quotes (R-D3, the alt-led trigger, copy-taking) need a **live-calibrated fill model** before any simulated P&L counts. Measured from Tokyo: ~11% of signals fill, and those fills lose. The visible book at match time is not a fill model under the taker hold.
- The fee cut on 2026-11-20 23:59 UTC (BTC 5m taker 0.07 → 0.05) is worth ~0.5¢/share. It doesn't change this verdict.
- Maker-side strategies are not held; see `f7i-live-arms.md` and `fee-change-nov-2026.md` (maker rebates end for our size).
- Any other bot that settles via Gamma `?slug=` without `closed=true` has the same settlement bug.
- Two pieces of infrastructure are reusable: a bot that runs from its own checkout beside other bots on a shared wallet, and self-healing for a wedged HTTP/2 connection.
