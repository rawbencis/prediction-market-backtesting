# NEX retest plan: every tested strategy under Polymarket's new engine (written 2026-12-14 ~22:00 UTC)

Supersedes the ranking in `reports/dublin/2026-12-08-nex-retest-list.md` (branch `research/overnight-1208`) where the two differ; that list's re-test commands and bars still apply unless changed here. Code: `nex/` on branch `claude/project-thread-qeqg29`.

## 1. What changed (sources at the end; checked 2026-12-14)

| Item | Before | NEX | Date | Confidence |
|---|---|---|---|---|
| Engine | Legacy, ~1 s processing at signal time (our R-D3 live: send→ack p50 976 ms, p90 1,925 ms; 189 ms idle) | Rust rewrite; sandbox p99 place 1,392 → 6.8 ms, cancel 716 → 3.9 ms; 100k cmd/s; deterministic matching, matches before on-chain settlement | Live 12-14 06:00–08:00 UTC window + 5 min close-only | Dates primary (Polymarket devs); latencies are Polymarket's sandbox numbers, not end-to-end |
| **Crypto taker delay** | 150 ms (since 09-04; held orders cannot be cancelled) | **Stays 150 ms on NEX, cut to 100 ms on 12-18 15:00–16:00 UTC** | 12-18 | Primary (PolymarketDevs post, quoted in search result; X page itself not readable from here) |
| Order reply | Could return "delayed" + `associate_trades` | Delay < 1 s → reply waits for the match result. `associate_trades` gone. One trade id per settlement group; read fills from `maker_orders`. `MATCHED` has empty `transaction_hash` until `CONFIRMED`; `MINED` gone; `FAILED` can still become `CONFIRMED`; events can arrive out of order; dedupe on (trade_id, order_id) | 12-14 | Secondary (launchpoly), consistent with changelog |
| User feed | — | Every accepted order gets an `order` event (incl. never-resting); sub-min remainder → `CANCELLATION`; FOK that can't fill → rejected, no event; "Channel buffer full" disconnects on bursts | 12-14 | Secondary |
| Self-trade prevention | — | Incoming order hitting own resting order: remainder cancelled | 12-14 | Secondary. **Matters for two-sided makers / pair strategies on one wallet** |
| Market feed | — | `book` and `price_changes[]` get `epoch` (UUID) + `seq`; sizes to 6 dp; `price_change` only for subscribed tokens; `best_bid_ask` only on price change; book `hash` → "" on 12-29 | 12-14 / 12-29 | Secondary + PolymarketDevs |
| REST | — | `GET /data/orders` with `asset_id` needs `market`; `/orders`, `/v1/trade/open-orders` drop `asset_id`/`token_id`; malformed ids → 400; trailing slash → 404; follow `next_cursor` until `LTE=`. CLOB price-history removed 12-11 (410) → Data API `/v2/prices-history` | 12-11 / 12-14 | Changelog 11-11 (primary) + secondary |
| Approvals | — | Only max pUSD approval accepted | 12-29 | Secondary |
| Fees / rebates | 0.05·p(1−p) BTC 5m/15m, 0.01 other crypto; tiered maker rebates from $200k | **No change announced** | — | No source mentions a change: verify `fee_rate_bps` in new prints |
| Cancel priority | None | No documented cancel-before-match rule; cancels just get fast | — | Absence of evidence |

**SDK trap found today.** `py_clob_client_v2` 1.2.2 (pinned in `lp-arb-probe`, probably in other bots) makes `post_order()` poll `get_trades` until each fill has a transaction hash, for up to 30 s. On NEX a matched trade has no hash until `CONFIRMED`, so **every filled order blocks the calling thread for seconds**. 1.2.3 removes this ("returns as soon as the order is matched or placed"). Upgrade every live bot to 1.2.3.

### What the change means for us
Our edge-killer was ~800 ms of engine queueing at signal time on top of the 150 ms hold. NEX should remove most of the queue; the hold stays until 12-18, then 100 ms. Expected send→match at signal time from Dublin: ~150–200 ms (12-14..18), ~100–150 ms after. Against that, every maker now cancels in single-digit ms, i.e. well inside our 100–150 ms hold, so stale quotes will be pulled more reliably. **Which effect wins is the whole question; it is measurable before risking a cent** (§3 step 2–3).

Three regimes for every read: `legacy` (< 12-14 06:00), `nex150` (12-14 08:05 .. 12-18 15:00), `nex100` (≥ 12-18 16:00). Final reads use `nex100` only; `nex150` is a dry run of the pipeline.

## 2. Every tested family, mapped to what changed

Revival chance is my prior before any post-NEX data. "Speed" = died on send→match latency; "queue" = on resting-order adverse selection; "calib" = the price was right, no engine change helps.

| # | Family | Died on | NEX lever | Revival | Retest | Phase |
|---|---|---|---|---|---|---|
| 1 | **R-D3 BTC 8 bp** (Binance fut ≥ 8 bp/500 ms → FAK favoured side, 5m) | Speed: ~1 s processing; live fills were the losing half | Queue gone, hold 150→100 ms | **High-ish** | Paper arms across the cut + `quote_decay.py`; then 5-share live | A→C |
| 2 | R-D3 BTC 4 bp | Speed | Same | Medium | Same, only if #1 passes | C |
| 3 | R-D3 ETH/SOL/XRP 4–8 bp | Speed (value gone by +1 s; ETH 8 bp +13.9¢ at seen ask) | Same; alts have 0.01 fee | Medium for ETH 8 bp | Paper arms already on dublin 2? If stopped, restart 4/8 bp alt arms | A→C |
| 4 | R3T late tail (60–120 s left, ask 10–30¢) | Not dead: holdout 11-30..12-13 **due now** (legacy data) | — | — | Read once as frozen. Days lost to recorder gap 12-05..08 | A (today) |
| 5 | Lighter × Polymarket arb > 4¢ (BTC 15m) | Speed: PM hedge 1 s late, paid 7.5–9¢ | PM leg ~150 ms | Medium | Tokyo shadow on nex100 days, then 5-share probe PM-first from Dublin | B→C |
| 6 | PF1 (arb, PM leg first, Dublin) | +0.4¢ on clean books | Same | Low | V0 rerun on nex100 week, clean books only | B |
| 7 | Lead-lag fair-value taker | +$440 → −$26 at 250 ms | ≤ 150 ms send→match | Medium | `fair_map.py`/`leadlag.py` on nex100 days at measured latency | B |
| 8 | R-D2 late breakout | Speed | Same | Low-med | `breakout_shadow.py eval --taker-delay-ms <measured>` | B |
| 9 | M2 final-minute tail / OhioAI late tail | Partly speed, partly calib | Same | Low | M2 grid on nex100 days | B |
| 10 | F7i improve-maker with alt-book pulls (R-D4/R-D5) | Queue: cancel landed late, −1.4¢/share live | **Our cancels now land inside the taker hold** | **Medium-high** (only maker idea NEX directly helps) | `nex` scenario in `pmlat.py` with measured cancel latency; replay `f7_altpull.py` | B→C |
| 11 | Join-maker with alt pull (F3/F3i) | Queue position | Fast cancel helps, queue doesn't | Low-med | `p2_join.py DAY nex …` | B |
| 12 | Lighter fast-pull maker (L1) | Lighter's own cancel latency; PM was only the reference | None (Lighter unchanged) | None | — | — |
| 13 | One-touch MM (Tokyo shadow) | 94% buys picked off | Fast cancels | Low-med | Split shadow read at 12-14 08:05; frozen rule on post-cut part | B |
| 14 | Two-sided quoter v1/v2; martingale both sides | Queue (martingale passes only at queue front) | Self-trade prevention now cancels crossing own orders | Low | Only if #10 shows makers can survive | — |
| 15 | Octopus copy (Tokyo, live) | Signal latency (RTDS ~350–470 ms) | Order leg faster; signal side unchanged | — | **Compatibility check, not a retest** (§3 step 1) | A |
| 16 | Wallet copy `0x239e726f` queue edge, F1, F2 front-running | ~8 ms race | Faster engine tightens it | None | — | — |
| 17 | Pascal × PM, Lighter TL1/LF1/CS1/HP1/TL1H | Capacity or Lighter calib | None | None | HP1/TL1H continue on their own schedules | — |
| 18 | Calibration deaths: level map, final-minute favourites, late dump, candle count, reversal dip, bet-again, BTC overlay, fixed-time calibration, regime blocks, Coinbase/Deribit lead, sibling 15m/5m, cross-asset pairs, two legs, fav-hedge, LT1 ladder+TP, favourite flips, deep bids, same-token round trip, paired-token gap, R-D1 momentum, R-D3 2 bp alts | Price was right | None | None | **One cheap sanity check only**: rerun the calibration table (win rate vs ask by time-left) on the nex100 week; if it still matches within 1–2 pts, these stay closed | B |

## 3. Plan, in order

**Phase A: today/tomorrow, read-only or near-zero risk**
1. **Live-bot compatibility (before anything else; things may already be broken since 08:05 UTC).** On Tokyo and Dublin, every bot that trades (Octopus, poly-maker, superscalper, polyparrot, rd3_live, lp-arb-probe, hp1-probe): grep for `associate_trades`, `asset_id=`/`token_id=` on `/orders` or `/data/orders`, `transaction_hash`/`transactionsHashes` used to price fills, `MINED`, book `hash`, trailing-slash URLs, strict JSON schemas on WS messages; upgrade `py_clob_client_v2` to 1.2.3. Check journals since 08:05 UTC for 400/404s and stuck `post_order` calls. I can't reach those repos or boxes from here; one-liner for the boxes: `grep -rnE "associate_trades|transactionsHashes|MINED|asset_id=|token_id=|py_clob_client_v2==1\.2\.2" ~/*/ --include=*.py --include=*.txt --include=*.toml 2>/dev/null`.
2. **Recorders:** `updown-rec`/`shadow_rec.py`, `hourly-rec`, `feeds-rec`, `updown-act-poll` healthy after the pause? `shadow_rec.py` tolerates the new keys and empty tx hashes (checked in code: unknown keys ignored, empty hash → zero bytes) but has **no `seq` gap detection**, and anything deduping prints by tx hash breaks (empty until CONFIRMED). Expect a 06:00–08:05 hole; `quote_decay.py` drops it.
3. **R3T holdout read** (legacy data, frozen, due on/after 12-14). Run it as registered.
4. **Quote-decay baseline:** `python nex/quote_decay.py --days 2026-12-01..2026-12-14 --bp 8 --rec ~/shadow-rec --out ~/nex-decay.csv` on Dublin. Gives, per day and regime, share of the favoured ask still shown at +100/250/500/1,000 ms after a BTC 8 bp move, median maker pull time and median competing-taker time. Rerun daily; it is the cheapest read on "who wins on NEX".
5. **Latency probe (needs your go-ahead: places real post-only orders, 5 shares at 1¢, cancelled after 1 s, max $0.05 each):** dublin 2, `python nex/nex_probe.py --dry` first, then `--n 20` idle and `--n 20 --signal 8` at signal time. Measures send→ack, send→user-feed, send→market-feed, cancel→ack/user/gone. Compare with legacy idle 17/26/290 ms (visible p10/p50/p90) and 976 ms at signal. Repeat on 12-18 after the cut to 100 ms.

**Phase B: nex100 week (12-18 16:00 → 12-25), replays on fresh recordings, no money**
6. Rows 1, 3, 5–11, 13 and the calibration sanity check (row 18), each with its 12-08 bar, latency inputs = the measured probe numbers, and the fill model recalibrated: "still shown at +d" is not a fill (live gap 10–13¢ on R-D3 2 bp). Use the probe's send→match at signal time as the delay and count only quotes still shown *and* not taken by a print before our match.
7. Kill early: if `quote_decay` shows shown-at-+250 ms falling below its legacy level (74–86%) and pull_p50 under 100 ms, makers are using the fast cancels; rows 1–9 (all takers) lose most of their chance, and row 10 (our own fast-pull maker) becomes the lead.

**Phase C: live micro-probes, one at a time, each needs your explicit go**
8. R-D3 BTC 8 bp live, 5 shares, caps as 12-03 (daily loss $20, notional $300, stop at −$40), bar from 12-08: ≥ 150 fills, fill rate ≥ 60%, ≥ +2¢/share with 90% CI lower bound > 0.
9. Then, by Phase B result: F7i fast-pull maker live, or Lighter × PM arb probe PM-first.

## 4. What I need from you
- Go/no-go on the latency probe (step 5): ~$0 risk, but it is live orders from the dublin 2 wallet.
- Whether to reuse the "Build overnight Dublin research pipeline" setup to run Phase A steps 2–4 and Phase B unattended on Dublin.

## Sources
- PolymarketDevs, "CLOB API updates: crypto taker delay, order book hash and approvals" (x.com/PolymarketDevs/status/2130698594223271951, via search snippet)
- launchpoly.com/blog/polymarket-nex (dates, order/trade/WS changes)
- dev.to/almachquant/polymarket-nex-everything-trading-bot-developers-need-to-know-about-the-new-rust-exchange-2g45 (sandbox latencies, 12-11/12-14/12-18/12-29 dates)
- phemex.com/news/article/polymarket-deploys-nex-matching-engine-cutting-order-latency-by-995-105609 (12-04)
- aicoin.com/en/article/560883
- `py_clob_client_v2` 1.2.2 vs 1.2.3 wheel diff (PyPI), read 2026-12-14
- `reports/dublin/2026-12-08-nex-retest-list.md` (earlier list, bars and commands)

## Update 2026-12-14 ~22:30 UTC: first NEX read (17 signals, BTC 8 bp, Dublin recorder, `nex/quote_decay.py`)

| Share of favoured quotes still in the exchange's book | Legacy 12-01..14 (4,712 signals) | NEX 12-14 (17 signals) |
|---|---|---|
| 100 ms after the Binance trade (about when Dublin receives it; `bn_lag` 107 ms) | 97% | 24% ± 10 |
| 200 ms after | 90% | 6% ± 6 |
| At the earliest moment a Dublin order could match (`own`, ~260 ms) | 81% (ignores the old ~800 ms queue) | 6% (1 of 17) |
| Removed by another taker / cancelled by the maker / stays | 11% / 87% / 3% | 35% / 53% / 12% |

- The 150 → 100 ms taker-delay cut on 12-18 cannot help: most quotes are gone before Dublin even receives the signal.
- Dublin's Polymarket feed now arrives late in bursts (lag p50 10–100 ms, p90 80–470 ms minute to minute; best case still 8–9 ms, recorder at 9% CPU, load 0.17). Our seen ask is often stale; "still shown in our feed" overstates what is takeable.
- Dublin receives Binance futures ≥ 101 ms after the trade (`fut_lag` p10 101, p50 up to 250 ms).
- **Ranking change:** rows 1–9 of §2 (all Binance-triggered takers and the arb's Polymarket leg) drop to "closed unless this reverses"; no live R-D3 probe. Row 10 (F7i fast-pull maker) is not a clear win either: takers now remove 35% of these quotes, and a pull from Dublin starts 107 ms late. Confirm on ≥ 200 NEX signals before calling it final; rerun daily.
- Still worth reading on NEX: the calibration sanity check (row 18), the one-touch shadow split at the cut-over (row 13), H1 1h/4h (12-16), and the R-D3 paper arms on dublin 2 split at 12-14 08:00 UTC as an independent check.
