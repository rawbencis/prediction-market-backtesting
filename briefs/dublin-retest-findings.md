# Dublin retest: findings log (from 2026-11-15)

Companion to `dublin-speed-retest-plan.md`. Overnight work ran on the Dublin box (Claude Code), local branch `research/dublin-retest` in `~/dublin-retest/repo` (latest `be9e450`). It isn't pushed: the box has no GitHub credentials.

## R-D3 registration: Dublin taker on BTC 5m after a Binance move (frozen 2026-11-15 ~09:15 UTC)

**Source:** the taker-edge-at-landing table, built from 2026-11-14 data only. On that day, BTC 5m after a 2–5 bp Binance move with 30–120 s left showed:

| Signal | n | Edge 2 s after landing at 100 ms | Against the settlement outcome |
|---|---|---|---|
| Spot | 591 | +3.32¢/share [+2.65, +4.12] | +2.95¢ [+0.98, +5.09] |
| Futures | 629 | +3.72¢ | +5.25¢ |

- With 120–300 s left (n 2,575): +1.41¢ at a 100 ms landing, +1.29¢ at 165 ms, +0.92¢ at 300 ms.
- These are the best cells of a small grid on one partial day, so they're optimistic.
- No 2026-11-15+ data had been used for any taker result when this was frozen.

**Rule**
- **Signal:** a Binance BTCUSDT **USD-M futures** trade (aggTrade) completes a move of ≥ 2 bp within the trailing 500 ms, measured from the price 500 ms earlier. Debounce: 2 s.
- **Side:** the side the move favours (UP if the price rose).
- **Market:** the BTC 5m window live at the time, with 30–300 s left; the favoured side's ask as seen must be 0.10–0.90.
- **Order:** FAK buy 5 shares, limit = the seen ask + 1¢. Several entries per market are allowed (one per debounced signal).
- **Timing (dsim `dublin` scenario):**
  - decision at the signal's receipt on the Dublin box + 1 ms;
  - order on the exchange after that day's measured send-to-book p50 (22 ms if unmeasured);
  - match after the 50 ms taker hold, against the recorded book standing then;
  - fill only if ≥ 5 shares at ≤ limit; other takers first on ties.
- **Money:** fee 0.07·p(1−p); held to settlement on the Gamma winner.
- **Descriptive only:** spot signal, 30–120 s vs 120–300 s, 2 s mid markout, `tokyo` and `colo` scenarios.

**Count, pass and kill**
- **Count:** from 2026-11-15 00:00 UTC.
- **Pass** (read at ≥ 14 settled days, ~2026-11-29), all of:
  - ≥ 1,000 fills;
  - net ≥ +1.0¢/share against settlement;
  - day-bootstrap 90% CI lower bound > 0;
  - `tokyo` clearly worse than `dublin`.
- **Kill:** CI upper bound < +1.0¢ after 14 days.
- **Not read before day 14.** A live micro-test (5 shares) can run in parallel to measure real fills and competition. It's a separate decision for the operator.

## 2026-11-15, after the first night

### Settlement (pinned)
- **5m, 15m and 4h** settle on Chainlink's **60 s TWAP stream** (BTC/USD, ETH/USD, …).
  - **Open** = the 60 s TWAP value at the window's start second.
  - **Close** = the 60 s TWAP value at the end second.
  - This reproduces Gamma winners on **83 of 83** BTC 5m/15m windows checked; Chainlink spot at the open gets only 80 of 83.
  - 57 of 140 windows couldn't be checked because of gaps in the deprecated public feed.
- **Implications:**
  - The strike is known at the start of the window (the TWAP of the previous 60 s), so the "strike still forming" idea is closed.
  - The closing average covers the **last 60 s** for every window length. The plan assumed 30 s for 5m; this corrects it.
  - A fair value needs W = 60 s throughout.
- **1h** markets settle on the **Binance BTC/USDT 1H candle**, close ≥ open. **Daily** markets settle on the Binance 1m close at 12:00 ET against the previous day's; a tie pays 50/50. There's no oracle, so a Binance-driven fair value has no basis risk. This adds a strategy candidate; the recorder doesn't cover these markets yet.
- **Fees** (`crypto_fees_v2`): taker pays 0.07·p(1−p); makers pay 0; makers share a pool of 20% of taker fees, not paid per fill. Tick 0.01 (0.001 near the extremes). Minimum size 5.
- Taker delay is switched on (`itode: true`), but its length isn't exposed. **Measured on 2026-11-17 at ~150 ms; see below.**
- **Reference prices:**
  - The PolyBolt socket (`price.crypto`, `price.crypto.twap`, window 60) needs CLOB API credentials.
  - The legacy public RTDS topics (`crypto_prices_chainlink`, `crypto_prices_twap_sixty`) still work but are deprecated and have gaps.
  - The 30 s TWAP topic is gone.
  - `feeds_rec.py` records the legacy topics plus Coinbase and Deribit (`.100ms` batches).

### Order path from Dublin (`order_probe.py`; 165 overnight cycles + ~30 earlier; 0 fills; every cancel confirmed)
| | p10 | p50 | p90 |
|---|---|---|---|
| Post ack round trip | 34 ms | 37 ms | 44 ms |
| Cancel ack round trip | 30 ms | 32 ms | 39 ms |
| Order sent → on the book (hourly medians) | | 21–27 ms (02:00 UTC: 228 ms) | |

- The book-based tails are contaminated: other traders' 5-share orders at 1¢ match our detector. The fix is a unique size (e.g. 5.17).
- **Latency budget as first estimated** (Dublin, excluding processing; superseded below, the 50 ms hold was wrong):

| Path | Estimate |
|---|---|
| Polymarket-local trigger → taker match | 9 + ~22 + 50 hold ≈ 80 ms |
| Binance trigger → taker match | 109 + 22 + 50 ≈ 180 ms |
| Binance trigger → maker cancel lands | 109 + ~20 ≈ **130 ms** |

### Speed atlas, 2026-11-14 (Binance moves ≥ 2 bp in 500 ms; delay from the Binance trade to the Polymarket book change)
| Book | Reprice delay p25 / p50 / p75 | Stale ask still hittable at +130 / +160 / +200 ms |
|---|---|---|
| BTC 5m | 108 / 296 / 623 ms | 0.8 / 0.8 / 0.7 |
| BTC 15m | 102 / 233 / 491 ms | 0.8 / 0.7 / 0.6 |
| ETH, SOL, XRP, DOGE 5m | 28–38 / 72–104 / 136–236 ms | 0.4–0.5 / 0.4–0.5 / 0.3–0.4 |
| Alts 15m | 42–61 / 95–120 / 199–359 ms | 0.6 / 0.5 / 0.5 |

- The **BTC books are the slow ones.** The first real reactions come at ~100 ms (the Tokyo→London transit); the median is 230–300 ms. A Dublin taker (~180 ms) usually still finds the stale quote. This is OhioAI's market.
- Alt delays at p25 are faster than physics allows for a reaction to that trade, so they include unrelated book churn. The alt numbers are upper bounds on staleness.
- **5m vs 15m of the same asset:** 5m reprices first 55% of the time, with a median gap of 11 ms. **There is no 5m→15m lead-lag**; T4 in that form is closed.
- **BTC vs alt 5m books on the same move:** BTC reprices first only 19–24% of the time; alts lead by a median of 210–280 ms.

### Taker edge at landing (2026-11-14; EV per attempt = 2 s mid minus price minus fee, 0 if nothing was hittable)
- **BTC 5m pays; other assets don't.**
  - BTC 5m best cells are shown in the R-D3 section above.
  - BTC 15m 2–5 bp / 30–120 s: +6.21¢ at the 2 s mid, but n = 36, and only +0.22¢ [−8.7, +11.0] against settlement. BTC 15m with > 300 s left (n 2,982): ≤ 0.
  - DOGE, SOL and XRP: mostly −1 to −3¢. ETH is near zero, slightly positive only at a 100 ms landing with 30–120 s left.
  - 5–10 and 10+ bp buckets: ≤ ~100 events each, too few to read.
- **Speed matters:** BTC 5m 2–5 bp, 120–300 s left: +1.41¢ at 100 ms → +1.29¢ at 165 ms → +0.92¢ at 300 ms. With 30–120 s left: +3.32¢ → +1.99¢.
- **Alt-led BTC 5m trigger** (≥ 2 alt books moved their stale side within 300 ms, BTC's hasn't; ~15,800 triggers): −1.0 to −2.1¢ in every cell and at every landing delay. **Closed.**
- The 2 s mid measure and the settlement result agree only for BTC 5m.

### Trade-print timing and simulator validation
- 94.3% of the day's 437,553 prints match a book row. A print is stamped a median **21 ms after its match** (p10 15, p90 41, p99 81 ms). dsim uses the per-print match time, falling back to print − 21 ms.
- **V2** (simulated orders at OhioAI's taker fills): 69.5% fill.
  - For the 80% of its prints that match a book row, the level is visible at match time every time. The misses come from the tie rule counting OhioAI's own print as a competitor (fix requested).
  - The ~20% unmatched prints are likely sweeps below the top level, which isn't recorded. **The book timing is validated.**

### Fav-hedge (buy the favourite, hedge the other side below 1), BTC 5m, dev day 2026-11-14
- 2,304 configs: median −$10.1/day (−2.7¢/$); 9% positive; 2.3% with lower bound > 0, which is about what chance gives. Leg 1 as maker: median −$6.6/day; as taker: −$16.2/day.
- **Candidate A** (frozen 00:40 UTC: t = 240 s, X = 0.6, maker leg 1, o = 2¢, re-price, hold): +$6.18/day on dublin/pess, +2.59¢/$, CI [+2.12, +3.16].
  - It's **near-certain-favourite carry**: about $0.10 per hedged pair. All 10 unhedged legs were bought at 0.98 and happened to win; one loss costs about −$4.90, a tail the CI can't see.
  - **Tokyo is only $0.70/day worse**, so the edge isn't from speed, and A **fails that part of the pass rule**.
  - It loses on BTC 15m and ETH 5m.
- **Candidate B:** re-pick on all 7 dev days on 2026-11-21 00:30 UTC (`repick_B.sh`, nohup, doesn't survive a reboot). Holdout Nov 21–27.
- **Verdict so far:** not a speed edge, and its tail risk isn't covered. It stays on the holdout as a formality.

### Incidents
- The agent's job used ~1.7 GB and caused `momentum-eval` to be OOM-killed at 00:25 UTC (R-D1 isn't affected: it counts from Nov 15). Heavy jobs now run under `systemd-run --user --scope -p MemoryMax=1200M`.
- The agent's session was lost from ~01:00 to 08:40 UTC; background jobs kept running.

## 2026-11-17: live box (dublin 2) and the real taker hold

### Live box set up
- Box `dublin 2` (c7i.large, eu-west-1c, IMDSv2, role `instanceRole` with read access to `/rd3-live*` only). The bot `research/rd3-live` is at commit `538f3c8`, with pinned SDK `py-clob-client-v2==1.2.0` and the coincurve signer (signing takes ~0.9 ms).
- `--selftest` passed: the post-only 1¢ order went live and was cancelled, and the FAK with nothing to match was classified `nofill`. 0 open orders afterwards.
- **Deposit-wallet lesson.** New Polymarket accounts are deposit wallets: signature type 3, and types 0, 1 and 2 are refused ("use the deposit wallet flow"). **The funder must be the deposit wallet derived from the signer key.**
  - That's the account's `proxyWallet` in the Gamma `public-profile`, here `0xBf9E…b1AB`.
  - It is **not** the address shown on the Deposit page (`0x0c01…`, a forwarding address).
  - With the wrong funder, every SDK fails with "the order signer address has to be the address of the API KEY". The new `polymarket-client` SDK then classifies the key as a "session key". That is the tell.
- The bot's signer key dates from 2022, so it's not a fresh key. The operator should keep nothing else on that address.

### Taker hold measured: ~150 ms, not 50 ms
- Test: 10 rounds from dublin 2 with the bot's warm client. Each round sent a post-only 1¢ order and a 100-share FAK at 1¢ on a window not yet open (no match possible).

| | p50 | min | max |
|---|---|---|---|
| Sign | 0.9 ms | 0.9 | 1.2 |
| Post-only round trip | 36.2 ms | 32.0 | 293.7 |
| FAK round trip | **187.5 ms** | 179.5 | 196.0 |

- The FAK is held **~150 ms** longer than a post-only order, very consistently. This happens even though it can't match, so it's a fixed hold on every taker order. Maker cancels aren't held.
- **Corrected latency budget:** Binance trigger → taker match ≈ 109 + 22 + **150** ≈ **280 ms**, not 180. That is about the BTC 5m median reprice delay (296 ms), so roughly half the stale quotes are gone by the time our order matches. The ones still there are the ones makers chose not to pull.
- **What this means for R-D3:**
  - The registered `dublin` scenario uses a 50 ms hold, so it's optimistic by ~100 ms.
  - At ~300 ms on 2026-11-14, the 120–300 s bucket was +0.92¢, below the +1.0¢ pass bar. The 30–120 s bucket at that delay wasn't computed.
- **Decision recorded before any 2026-11-15+ result is read:**
  - The registered rule stands as written.
  - A `dublin150` scenario (hold 150 ms, otherwise identical) is added as a descriptive read at day 14.
  - For any live-money decision, `dublin150` is the number that counts. A pass at 50 ms that fails at 150 ms is treated as no edge for live trading.
- **Implication for the feed-race idea:** the hold is fixed, so the 109 ms Binance transit is now the only part we can shrink. A closer leading feed (Coinbase us-east, Deribit London) is worth more than before.

## 2026-11-18: interim look at R-D3 (operator decision, day 3)
- **Why:** the operator wants to know whether R-D3 is a disaster, neutral or promising before leaving it for the rest of the 14 days. Days counted: 2026-11-15, -16 and -17.
- **Allowed outcomes, fixed before looking:**
  - **Stop early (disaster):** with ≥ 300 dublin fills, net against settlement ≤ −2.0¢/share and the day-CI upper bound < 0; or the fill pace makes ≥ 1,000 fills by day 14 impossible (< ~70 fills a day).
  - **Promising:** net ≥ +1.0¢/share with day-CI lower bound > 0. No action beyond starting the `dublin150` implementation sooner.
  - **Anything else is neutral:** leave it running untouched to day 14.
- **No change to the rule, scenarios or pass/kill criteria** follows from this look, whatever it shows. The day-14 read stays the decision point. Because of this look, a marginal pass at day 14 should be treated with extra caution.

### Interim result (read 2026-11-18 ~09:15 UTC; `~/rd3-res/rd3-2026-11-1{5,6,7}.csv`; `pnl_c` is ¢/share net of fee against the Gamma winner)
| Cell | Attempts | Fills (rate) | Fills per day | Net ¢/share | 90% day-CI | 2 s markout |
|---|---|---|---|---|---|---|
| **fut / dublin (registered)** | 7,716 | 6,703 (87%) | 3,068 / 2,041 / 1,594 | **+3.70** | [+3.26, +4.00] | +3.11 |
| fut / tokyo | 7,719 | 5,674 (74%) | 2,648 / 1,625 / 1,401 | +3.48 | [+3.21, +3.66] | +3.48 |
| fut / colo | 7,709 | 7,034 (91%) | | +3.78 | [+3.44, +3.99] | +3.11 |
| spot / dublin | 6,547 | 5,667 (87%) | | +2.79 | [+2.23, +3.66] | +3.13 |
| fut / dublin, 30–120 s left | 1,062 | 866 (82%) | 428 / 242 / 196 | **+9.86** | [+7.90, +11.62] | +7.28 |
| fut / dublin, 120–300 s left | 6,654 | 5,837 (88%) | | +2.79 | [+2.54, +2.95] | +2.50 |

- **Verdict under the pre-set rule: promising.** Net +3.70¢ is well above +1.0¢, and fills are ~30× the pace needed.
- **Caveats, which matter more than the headline:**
  - **Tokyo is barely worse per fill** (+3.48 vs +3.70); it loses mainly on fill rate (74% vs 87%). Per attempt: dublin ≈ +3.2¢, tokyo ≈ +2.6¢. So most of the edge looks like a **slow repricing over seconds to minutes**, not a millisecond race. The 2 s markout and the settlement result agree, which fits that reading. The pass rule's "tokyo clearly worse" is not met yet.
  - **The simulation still uses a 50 ms hold.** The real hold is ~150 ms. Since the edge survives Tokyo-like timing, the hold may cost less than feared, but only `dublin150` can say.
  - **3 days is too few for a day-bootstrap:** the CI is far too narrow. Fills inside one 5-minute window share one outcome. A window-cluster bootstrap is the honest interval.
  - Fill counts fall day to day (3,068 → 1,594), probably tracking volatility.
- **Next (descriptive, outside the registration):** `dublin150` and `dublin250` on the same 3 days; a window-cluster bootstrap; the dublin 2 paper run's book-survival numbers. The registered R-D3 stays untouched to day 14.
