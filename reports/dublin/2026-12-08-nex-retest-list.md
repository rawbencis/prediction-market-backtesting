# Re-test list for Polymarket's new matching engine ("Nex"), expected 2026-12-14

_Written 2026-12-08 on the Dublin recorder box. Part B of `2026-12-08-overnight.md`. Sources were fetched on 2026-12-08 by a web-research subagent; its quotes came through a page summariser, so spot-check any quote before relying on it._

## 1. What changes on 12-14, and how sure we are

**The engine switch is not confirmed by any Polymarket page.** The docs changelog confirms three small API changes for 12-14; the engine cut-over, its time and its effect on the taker delay come from news sites that relay X posts we could not open.

| Topic | What the sources say | Source, date | Confidence |
|---|---|---|---|
| Cut-over time | Nex goes live 2026-12-14 06:00–08:00 UTC; trading paused about 2 h, then 5 min close-only (or reduce-only) | KuCoin flash 12-02; MarsBit 12-02; Foresight and Phemex 12-04; The Defiant (undated) | Secondary only |
| Fallback windows | 15:00–16:00 UTC on 12-15, 18, 21, 23, 29 "if needed" | MarsBit 12-02 | Secondary only |
| Sandbox | "NEX sandbox maintenance today, 15:30–19:30 UTC … for cutover testing and a sandbox reset. The live exchange is unaffected." | status.polymarket.com notice, 2026-12-08 14:56 UTC | Primary |
| **Taker delay today** | "The taker delay on crypto markets is now `150ms`, up from `50ms`" (effective 09-04). A held order "cannot be canceled". The market-info spec still says 250 ms | docs changelog 09-04; `concepts/order-lifecycle` (undated) | Primary |
| **Taker delay after Nex** | Polymarket "will evaluate whether to keep these risk-mitigating latency measures"; the article expects them not to be removed soon | Foresight News 12-04, relaying a 12-02 post | Secondary only. **No source says the delay is shortened or removed** |
| Order and cancel latency | Sandbox p99 order placement 1,392 ms → 6.8 ms; cancel 716 ms → 3.9 ms. Shadow mode (11-13): 1.55 s → 3.76 ms, "does not represent end-to-end latency" | Phemex 12-04; TokenPost and RootData 11-13 | Secondary only |
| Cancel priority | Legacy: cancels "often took hundreds of milliseconds", no cancel priority. Nex: cancels "in single-digit milliseconds", matching "fully deterministic" | Foresight News 12-04 | Secondary only; no documented cancel-before-match rule |
| Fees | `fee = C × feeRate × p × (1 − p)`; BTC 5m/15m 0.05, other crypto 0.01; takers only. No change announced for 12-14 | `trading/fees` (undated); changelog 11-20 | Primary |
| Maker rebates | 0 / 3 / 7 / 10 / 15% of the taker fee, from $200k 30-day maker volume | `programs/maker-rebates` (undated) | Primary; unchanged |
| Order types and limits | GTC, FOK, GTD, FAK, post-only; 15 orders per batch; 1,000 ids per cancel; rate limiter in warning mode since 07-24 | API reference (undated); changelog 06-15 | Primary; no new type announced |
| **API on 12-14** | "`associate_trades` is deprecated on CLOB order and trade responses … Do not use it to track fills." `GET /data/orders` needs `market` with `asset_id`. `GET /orders` and `/v1/trade/open-orders` lose the `asset_id` / `token_id` filters | docs changelog 11-11 | Primary, firm |
| Request formats | Nex "makes no breaking changes to request and response formats" | TokenPost 11-13; KuCoin 12-02 | Secondary only |
| Protocol V2 / Exchange V3 | Already live (11-23, 12-01, 12-02), not a 12-14 item. `position_id` is the **outcome id** argument of the SDK (not an order id); the wire field stays `tokenId`. `py-clob-client-v2` is deprecated in favour of `polymarket-client` | `migrate/polymarket-v2/*`; py-clob-client-v2 README | Primary |
| Data API | v1 retired 11-02. Live: `https://data-api.polymarket.com/v2/trades?user=…`, `/v2/trades?condition=…`, `/v2/activity?user=…`, `/v2/leaderboard?time_period=…&category=…&sort_by=PNL` | docs; both checked from this box 12-08 23:09 UTC (HTTP 200) | Primary |

**What this means for the list below.** Our live R-D3 orders were acknowledged 976 ms (p50) after sending at signal time, against 189 ms on an idle market. The documented delay is 150 ms, so roughly 800 ms was engine queueing under load. If Nex removes the queueing and keeps the 150 ms hold, an order would match about 190–250 ms after the signal instead of about 1,000 ms. Faster cancels cut the other way: makers will pull stale quotes inside the 150 ms hold more reliably than today. Every row below is a test of which effect wins.

## 2. Ranked re-test list (died on speed, queue or processing delay)

Rank = (chance the change revives it) × (size if it does); my estimates, written before any post-12-14 data. "Paper +1 s" numbers are from `rd3-threshold-arms.md` (12-07).

| # | Family | Why it died | Backend change that would revive it | Data needed | Exact re-test | Bar (pre-registered here) | Days |
|---|---|---|---|---|---|---|---|
| 1 | **R-D3 BTC 8 bp** (Binance USD-M ≥ 8 bp / 500 ms → FAK favoured side) | Orders processed ~1 s after send; live fills at 2 bp were the losing half (−4.3¢ vs paper +6.15¢). 8 bp paper: +9.2¢ at the seen ask, +13.5¢ on the 46% still shown at +1 s | Send→match at signal time ≤ 300 ms | Paper arm log before/after; then live fills | dublin 2, `poly-maker` `research/rd3-live`: keep `rd3-paper-btc-8bp` running across 12-14; `live_vs_paper.py --paper EVENTS RESOLUTIONS 2026-12-14T08:00` for the split table; then live at 5 shares with `RD3_MOVE_BP=8`, same caps as 12-03 | Live: ≥ 150 fills, fill rate ≥ 60%, net ≥ +2¢/share with 90% CI lower > 0 (window bootstrap), and filled-minus-unfilled paper value within ±5¢. Stop at −$40 | 2 paper + 3–5 live |
| 2 | **R-D3 BTC 4 bp** | Same; paper +4.0¢ at the seen ask, +5.6¢ on survivors (39%) | Same | Same | Same with `rd3-paper-btc-4bp`, live `RD3_MOVE_BP=4` only if #1 passes | Same bar with net ≥ +1.5¢ | 2 + 3 |
| 3 | **Lighter × Polymarket arb > 4¢** (BTC 15m) | Polymarket hedge landed ~1 s late and paid 7.5–9¢ more; Lighter leg was fine (83–87% at 0 slippage) | Polymarket send→match ≤ 300 ms from Tokyo or Dublin | Shadow from recorded books (Tokyo `lp-arb-shadow`), then a 5-share probe | Tokyo: `~/lp-arb/code` shadow read for 12-14..12-20, then `lp-arb-probe` (remove the STOP file) Polymarket-first, 5 shares | Probe: ≥ 80 pairs, net ≥ +1.5¢/share, failed hedges ≤ 10% | 7 shadow + 2 probe |
| 4 | **R3T late tail** (60–120 s left, ask 10–30¢) | Not dead: frozen holdout 11-30..12-13, read once on/after 12-14 | Same as #1 | `~/shadow-rec` 11-30..12-13. **Recorder gap 12-05 14:00 → 12-08 22:54 UTC removes about 3.4 of the 14 holdout days** | `research/rd3-tail`, `frozen/R3T_pick.json`; command in `reports/dublin/2026-11-30-rd3-tail.md` | As frozen. A pass still only justifies a 5-share probe | 0 (read) + 3 live |
| 5 | **PF1** (arb with the Polymarket leg first, from Dublin) | +0.4¢ on clean books; the rest was feed stalls | Faster Polymarket leg makes the trigger price real | Tokyo `~/pf1-export` + Dublin books | `research/pf1`, `frozen/PF1_pick.json`; re-run V0 on 12-14..12-20 | ≥ +2¢ per attempted share on books ≤ 2 s old | 7 |
| 6 | **Lead-lag fair-value taker** | +$440 → −$26 once 250 ms was charged | Send→match ≤ 250 ms would put us at the edge of the old result; faster maker cancels work against it | `~/shadow-rec` pm + bn from 12-14 | `fair_map.py --rec ~/shadow-rec --days … --asset btc --tf 5 --src fut --lat-ms <measured>`, then `leadlag.py` | ≥ +1¢/share at the measured send→match, fills valued at the book after that delay | 7 |
| 7 | **R-D2 late breakout** (last 60 s, first ask to X¢) | Latency-bound | Same | pm books from 12-14 | `breakout_shadow.py eval --rec ~/shadow-rec --res <new dir> --taker-delay-ms <measured>`; new result dir, not `~/breakout-res` | Registered bar (≥ 14 d, ≥ 500 fills, ≥ +1¢, day CI low > 0) | 14 |
| 8 | **M2 final-minute tail / OhioAI late tail** | No cell qualified; partly speed (tail quotes vanish), partly calibration | Same; low prior | pm + act from 12-14 (**needs `updown-act` restarted**) | `research/m2-tail`, `run_queue*.sh` grid on new days | Frozen M2 bar | 10 |
| 9 | **F7i improve-maker with alt-book pulls** (R-D4/R-D5) | Cancel landed +90 ms after the signal and order went on book 190 ms after a move; live markout 0.00, −1.4¢/share | Single-digit-ms cancels and inserts: our pull would land before the taker's 150 ms hold ends | pm, tr for BTC + 4 alts | `f7_altpull.py DAY live improve` with a new `nex` scenario in `pmlat.py` (on-book and cancel = measured values); `rd45_report.py` | 1 s markout ≥ +0.4¢ and net ≥ +1¢/share, ≥ 500 fills, strict fills | 7 replay; live maker only after |
| 10 | **Join-maker with alt pull (F3 / F3i)** | Joined bids lose 1.1–1.4¢ in the first second; queue position | Fast cancels help; queue position does not change | Same | `p2_join.py DAY nex btc 15` with `PMLAT_STRICT=1`; `f3_maker.py` | Same as #9 | 7 |
| 11 | **One-touch MM** (Tokyo shadow) | ~94% of buys picked off | Fast cancels reduce pick-offs if we react within the taker hold | Tokyo `onetouch-shadow` | Split the shadow's read at 12-14 08:00 UTC; same frozen rule (`onetouch-mm-shadow.md`) | Frozen main-read bar on the post-12-14 part | 14 |
| 12 | Wallet copy `0x239e726f` queue edge; F1 follow-on; F2 front-running | ~8 ms race, queue priority | None expected: a faster engine makes these races tighter | — | Not scheduled | — | — |

## 3. Died on calibration or capacity: no backend change helps

Level map and cell W; final-minute favourites; late dump; candle count; reversal dip; bet-again; BTC spot overlay; fixed-time taker calibration; regime blocks; Coinbase/Deribit lead; sibling 15m/5m; cross-asset pairs; two legs that never communicate; fav-hedge; favourite ladder with take-profit (LT1); favourite flips; bids below the best bid; martingale both sides (passes only with queue-front fills); same-token round trip; paired-token gap; R-D1 momentum taker (signal has no value: −0.96¢ before latency); R-D3 at 2 bp on ETH/SOL/XRP (no signal value at the seen ask); Pascal × Polymarket (capacity).

## 4. Day-0 checklist for 2026-12-14 (read-only until step 6)

1. **Before 06:00 UTC:** confirm on status.polymarket.com that the window is posted. Leave the `rd3-paper-*` arms and the Dublin recorders running through it. Expect a book gap of about 2 h; replays must drop it.
2. **After reopening (≈ 08:05 UTC):** recorders healthy? `journalctl -u updown-rec -n 3` (`pm_lag_ms` p50 ≈ 8–10, `conns` 20–40); `updown-act` rows > 0; WS endpoints unchanged.
3. **Self-test signing, no order left on the book:** on dublin 2 run the `rd3_live` self-test (post-only 5 shares at 1¢ far from the market, wait for it in the open-order list, cancel). Check: Exchange V3 signing still accepted for `version: "v2"` markets; `GET /orders` without `asset_id` filter; order responses without `associate_trades` (the bot prices "delayed" fills with it: switch to `size_matched` or `GET /data/trades` first).
4. **Measure send→ack and send→visible, idle market:** 20 post-only orders at 1¢ and 20 cancels, as in the 11-14 order probe (`order_probe.py`); compare with 17 / 26 / 290 ms (send→visible p10/p50/p90) and 16 / 21 / 484 ms (cancel).
5. **Measure at signal time without taking risk:** the same post-only 1¢ order sent at the moment of an R-D3 8 bp signal (20 signals). This gives engine queueing under load with no fill. A marketable order's hold can only be measured with a real FAK: that is step 6.
6. **Compare the paper arms before/after** (`live_vs_paper.py --paper … 2026-12-14T08:00`): share still shown at +100 / +250 / +500 / +1,000 ms and value at each delay, BTC 4 and 8 bp. If quotes now vanish faster (still shown at +250 ms well below 74–86%), makers are using the faster cancels and rows 1–2 lose most of their chance.
7. **Only then, operator decision:** BTC 8 bp live at 5 shares, caps as on 12-03, read after 150 fills.
