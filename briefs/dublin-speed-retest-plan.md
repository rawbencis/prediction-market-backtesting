# Dublin speed retest: what to test and how (plan, 2026-11-14)

**Goal:** go back through every up/down strategy we've tested and find out whether an edge appears once we trade from Dublin (eu-west-1, next to Polymarket's London CLOB) instead of Tokyo.

**Bottom line before any data is read**
- **Dublin's big win is reacting to Polymarket's own data, not to Binance.**
  - A trigger from a Polymarket book or trade print now reaches the matcher about **60–65 ms** after the event, against about **285 ms** from Tokyo.
  - A Binance-triggered taker gains only about **10 ms** (≈ 164 vs 173 ms). It's still a race against OhioAI and anyone on a private Tokyo→London route.
- **Makers gain more than takers:**
  - We can post about 5 ms after seeing a new price level (Tokyo: about 240 ms), so we can be at the front of the queue. Every maker result we have passed only under the queue-front bound.
  - Cancels aren't held, so a Binance-triggered pull lands about 114 ms after the Tokyo print. That beats even a private-route taker (about 120 ms, which includes the 50 ms hold) by a few milliseconds; from Tokyo it doesn't.
- **New fact none of our studies model:**
  - Since **2026-08-07**, 5m markets settle on a **30 s Chainlink TWAP** and 15m on a **60 s TWAP**, and the price to beat is also TWAP-based.
  - All the June–July results (late breakout, calibration, flip stats, lead-lag fair value) were measured under snapshot settlement.
  - Our spot fair value N(ln(S/S0)/σ√τ) ignores the TWAP. That may be part of why it's badly calibrated.
- So the ranking puts maker-side and Polymarket-book-triggered strategies first, plus a TWAP-aware fair value. Pure Binance-taker rules are still tested, but their prior is weak.
- **No plan can guarantee a profitable strategy.** This one is built to find an edge if one exists at this speed, and to kill dead ends within days rather than weeks.

---

## 1. Latency budget (estimates; Phase 0 measures them)

All figures are milliseconds from the event, excluding our own processing (budget 1–10 ms).

| Path | Tokyo | Dublin | Note |
|---|---|---|---|
| See a Polymarket book or print | 116 (p50), 3.7% > 1 s | **9** (p50), 23 p90 | measured |
| Order or cancel leg to the London matcher | ~120 | **~5 (to verify)** | Dublin's 1.6–3.1 ms connect time is the Cloudflare edge, not the London origin; eu-west-1↔eu-west-2 is about 10 ms round trip |
| See Binance (Tokyo) | 3–5 | ~109 | measured |
| **Taker on a Polymarket-local trigger** (see + leg + 50 ms hold) | ~286 | **~64** | June–July late breakout: +4–5¢ at 0–250 ms, +1.5¢ at 500 ms |
| **Taker on a Binance trigger** | ~173 | **~164** | gain ≈ 10 ms |
| **Maker pull on a Binance trigger** (cancels not held) | ~123 | **~114** | |
| Fastest public-path Binance taker (London box) | — | ~160 | 110 + 1 + 50 |
| Private-route Binance taker | — | ~120 | published Tokyo⇆LD4 fibre ≈ 138 ms round trip (≈ 69 ms one way) vs ≈ 223 ms public |
| **Post a maker order after seeing a new level** | ~236 | **~14** | queue priority |

Implications:
- A Dublin maker pulling on Binance beats every Binance-reactive taker, but only by ~6 ms against private routes. A private feed route for us (~40 ms) or a box in eu-west-2 (~5 ms) widens that; price it with the `fastroute` / `colo` scenarios before buying anything.
- What's left for makers is flow informed *before* Binance reaches Europe: US-venue moves (Coinbase matches in AWS us-east-1), London venues (Deribit matches in Equinix LD4), and private-route takers. That is exactly the "adverse selection a 1–4 bp Binance trigger doesn't see" that killed quoter v2. The fix is more pull sources, not only a faster Binance feed.

---

## 2. Strategy list

### Tier 1: speed changes the answer (test first)

| # | Strategy | Prior result | What Dublin changes | Test |
|---|---|---|---|---|
| **T1** | **Late-breakout taker** (first-ever new high in the last 60 s, FAK at ask + 5¢) | Jun–Jul +4–5¢/share at 0–250 ms, dead by 2 s; Nov 11 Tokyo fills lost on 9¢+ spreads | Fill lands ~64 ms after the trigger, inside the profitable window | Registered Dublin row (§3) + exploratory spread ≤ 3¢ and TWAP-phase splits |
| **T2** | **Fast maker** (merges two-sided quoter v1/v2, pair maker, martingale F1/F2 queue cells, favourite-flip maker, same-token round trip) | Every realistic fill model loses; only the queue-front bound passes (F1 +0.7¢/$, F2 +1.2–1.6¢/$); profitable wallets buy pairs at ~0.96 | Queue front by posting ~14 ms after a level forms; pull at ~114 ms; extra pull sources (Coinbase, Deribit, sibling-book prints); fresh book | §5 S3 with a queue model, then a live tiny-order fill test as the arbiter |
| **T3** | **TWAP-aware fair value** (new) | Spot fair badly calibrated (fair 0–0.1 wins 26%) | Model settlement correctly; in the final 30/60 s part of the average is already locked; stale books are hit at ~64 ms | §5 S4: calibration first, then taker and maker-skew rules |
| **T4** | **Polymarket-internal lead-lag** (new): the first book to reprice (likely BTC 5m) leads slower books (15m, alts) | Not tested; Jun–Jul lag peak 0.4 s | We see the leader at 9 ms and hit a laggard ~64 ms later | Decided by the speed atlas (§4); rule frozen afterwards |
| **T5** | **Binance momentum taker** (OhioAI rule, M 2 bp / 5 s, cap 2¢) | Shadow since 11-14; OhioAI reacts ~100–200 ms before its match; copying it fails | −10 ms on the order path, plus a fresh book for the limit price | Registered Dublin row (§3) |

### Tier 2: plausible, depends on Tier 1 data

| # | Strategy | Why | Test |
|---|---|---|---|
| T6 | Fair-value lead-lag taker (k 0.65, θ 0.08; in shadow) | Same race as T5 with a model trigger; needs the TWAP fair from T3 | Keep the shadow; refit as a T3 variant |
| T7 | **Multi-venue lead**: Coinbase (us-east-1) and Deribit (LD4) moves reach Dublin before Binance's (~109 ms) | Feeds both T5 triggers and T2 pulls | Record the feeds from day 0; atlas after ≥ 3 days |
| T8 | Final-window certainty buy (OhioAI's alt sideline: last 30 s at 90–100¢) | Under TWAP the outcome locks early; small alt books reprice slowly | Folded into S4 (TWAP model, last 30/60 s) |
| T9 | Rebate / airdrop volume | Falls out of T2 as cost per $ of maker volume | T2 output table |
| T10 | Lighter cross-venue arb > 4¢ (frozen holdout from 11-13) | Lighter matches in Tokyo; Dublin only speeds the Polymarket hedge leg by ~10 ms | Read the holdout on Tokyo on **11-16** as planned |

### Tier 3: quick re-scans, expected dead (≤ 1 hour each)

| # | Strategy | Check |
|---|---|---|
| T11 | Paired-token gap taker | Episodes had a median < 1 ms, and 2.8% lasted > 250 ms. Count episodes lasting > 64 ms with ≥ 5 shares on both legs on Dublin data. Dead if < 0.5/day |
| T12 | Anonymous print-follow taker (follow a taker sweep on the same or a sibling book) | OhioAI copy at 0 ms detection was +1.7¢ [−0.5, +3.8] even for a known-good wallet. Atlas column only |
| T13 | One-touch MM shadow | Slow markets; Dublin helps pull-on-approach. Restart on Dublin only if the c7i.large has idle CPU after the recorder extensions |

### Not retested: speed doesn't touch why they failed

| Strategy | Why it stays closed |
|---|---|
| Fixed-time calibration (Study 4a), BTC overlay (Study 3) | The price was calibrated at 10 s snapshots; the sub-second part lives in T3–T6 |
| Cross-asset pair taker / maker | Correlation sets variance, not mean; the early catch-up (+17–31 milli) is below taker costs (~44 milli); orphan legs. No latency term |
| Martingale sizing (deep rungs, zone recovery, cross-market sequencing) | Sizing can't create EV; the base-fill markout is covered by T2 |
| OhioAI copy mirror | Decided 11-14: the edge must come from reacting to Binance directly (T5) |
| Lighter flip maker, Lighter→Polymarket signal, Lighter stale-quote taker | Lighter matches in Tokyo; Dublin is the wrong side |
| Myriad | Cents of liquidity |
| Outcome sign reversal (P = 0.485) | Not a speed effect; too small against a 1.75¢ fee |

---

## 3. Registrations (frozen 2026-11-14 ~22:00 UTC, before any Dublin strategy output exists)

The first Dublin `momentum-eval` report is due 2026-11-15 00:25 UTC, and `breakout_shadow` has never run on Dublin. **Valid only if no Dublin momentum or breakout output has been read; otherwise each count starts the day after the first read.**

- **R-D1, momentum, Dublin:** rule identical to the registered primary (BTC 5m, spot signal, M 2 bp, WIN 5 s, CAP 2¢, FAK 5 shares, 30–300 s left, ask 0.20–0.80, first fill per market), `tokyo` scenario evaluated on the Dublin box (i.e. a Dublin bot).
  - Count from 2026-11-15 00:00 UTC.
  - Pass: ≥ 14 settled days, ≥ 500 fills, net ≥ +1.0¢/share, day-bootstrap 90% CI lower bound > 0.
  - Kill: CI upper bound < +1.0¢ after 14 days.
- **R-D2, late breakout, Dublin:** rule identical to the frozen 2026-11-12 rule (first-ever X ∈ {60…80}¢ in the last 60 s, one trade per market, FAK 5 shares at trigger ask + 5¢), BTC 5m, `tokyo` scenario on the Dublin box.
  - Same pass/kill as R-D1, plus positive per attempt. Count from 2026-11-15 00:00 UTC.
  - Deploy: add the `breakout_shadow eval` cron (00:20 UTC) on Dublin.
- Both rules were set before the TWAP regime was considered. They're tested as frozen; TWAP-aware variants are new rules (S4).

---

## 4. Phase 0–1: data and the speed atlas (Nov 15–17)

### Phase 0: stop losing data, verify the venue (day 0–1)
1. **Archive Dublin recordings.** `~/shadow-rec` prunes after 14 days, and this data is the asset. Run a daily `aws s3 sync ~/shadow-rec s3://<bucket>/dublin/` before the prune (cron 23:50 UTC). Check EBS free space.
2. **Run backtests off-box.** Pull from S3 to the Tokyo box or a spot instance. The 11 Nov CPU starvation must not repeat on the recorder.
3. **Exchange parameters, daily:** taker delay (`shadow_rec.py check`; per market via `clob-markets/{condition_id}`), `feeSchedule`, rebate share, tick, minimum size. Log to `~/venue-params.csv`.
4. **Settlement spec:**
   - Read the rules text from Gamma for one BTC 5m and one 15m market: is the opening "price to beat" a TWAP of the window *before* the start or *after* it? If after, the strike is still forming during the first 30/60 s, which changes early-window fair value completely.
   - Record RTDS `crypto_prices_chainlink` and the TWAP topics (30 s / 60 s).
   - Reconcile our computed outcome against Gamma winners for ≥ 1 day; target ≥ 99.5% agreement.
5. **Recorder extensions (Dublin):**
   - Top 5 levels with sizes (queue modelling needs more than the top of book).
   - Coinbase spot matches and L1 for BTC/ETH/SOL/XRP/DOGE.
   - Deribit BTC/ETH perpetual trades and ticker.
   - Exchange and receive timestamps on everything.
6. **Order-path probe (needs trading keys on Dublin, your call):** post-only bids at 1¢ on BTC 5m (they never fill), then cancel.
   - Measures: post ack, cancel ack, time from POST until the order shows in our book feed, cancel-to-disappear time.
   - Also reads the `Poly-RateLimit-Warning` header and our tier (Standard: 40 orders/s, burst 60; 80 cancels/s, burst 120).
   - About 200 cycles a day, zero fill risk. This replaces the ~5 ms guess in §1.

### Phase 1: speed atlas (descriptive; no strategy result is read)
`speed_atlas.py` on Dublin days 11-14..11-16 (extend as days arrive). For every move event (venue ∈ Binance spot, USD-M, later Coinbase / Deribit; |move| ≥ 1 / 2 / 5 bp within ≤ 1 s) × every book (5 assets × 5m/15m):

| Column | Question it answers |
|---|---|
| reprice delay (first best-quote change toward the move; 50% / 90% of the 2 s mid change), in Polymarket exchange time | How fast are the makers we compete with? |
| stale-ask survival at move + {64, 114, 160, 200, 300} ms, with size left | Is a taker at our landing time still in time? (T5 / T6 / T7) |
| prints toward the move by time since the move, joined with `act_rec` wallets | Who wins the race, and how often OhioAI is first |
| prints against stale quotes between the move and the reprice | What a non-pulling quote loses, by pull latency (T2) |
| leader / laggard book and the laggard's delay after the leader | T4 alive or not |
| first venue to arrive in Dublin before the first Polymarket reprice | T7 alive or not |

**Gate:** a taker family stays alive only if, at its Dublin landing time, the stale ask is still there with ≥ 5 shares in ≥ 30% of events of its trigger size, and the average edge at the reprice exceeds the fee at that price (0.07·p(1−p)). Otherwise it's closed on the atlas alone.

---

## 5. Phase 2–3: one simulator, then the retests (Nov 15–27)

### `dsim.py`: one event-replay simulator for every strategy
- **Clock:** venue exchange timestamps. Our view of each feed = exchange ts + that day's measured receive delay. Scenarios:
  - `dublin`: measured per-day delays, order leg from the probe, proc 1 / 10 ms;
  - `tokyo`;
  - `fastroute`: Binance −40 ms;
  - `colo`: London box, ~1 ms leg.
- **Taker:** FAK / IOC arrives at T_a and matches at T_a + hold, against the recorded book at that instant (it already reflects other takers' prints and maker cancels). Walks levels up to the limit. On same-millisecond ties, others go first.
- **Maker:**
  - Post-only, rejected if it crosses on arrival.
  - Queue ahead = displayed size at our price on arrival (0 if we improved the level). It advances on prints at our price. Cancels are handled three ways:
    - `pess`: cancels never advance us (judged model);
    - `prop`: pro-rata;
    - `front`: upper bound.
  - Filled by prints at our price beyond the queue ahead, or by any print through our price, until our cancel *arrives*.
- **Money:**
  - Fees from the print's fee bps / `feeSchedule`.
  - The maker rebate goes in its own column. Makers must pass on markout *without* it.
  - Settlement on the Gamma winner.
- **Per fill:** markout vs mid at +100 ms / 1 s / 5 s / 30 s, settlement P&L, queue ahead at the fill, time since the last move on each venue.
- **Validation gates (before any strategy is read):**
  - **V1 synthetic:** flat book → no fills; planted lag → the taker detects it; calibrated book + stale quotes → the maker loses; fill models nested.
  - **V2 OhioAI taker replay:** an order at each matched OhioAI taker fill's match time, with its price as the limit, must fill at its price in ≥ 90% of cases. This validates book timing and the taker model on real fills.
  - **V3 OhioAI maker fills** (42% of its buys since 11-14): share our `pess` / `prop` models would have filled at its price and time. Coarse check.
  - **V4:** live calibration (Phase 4).

**Splits:** dev = 2026-11-15..11-20 (6 days), holdout = 11-21..11-27 (7 days). CIs bootstrap by market *and* by day; report the wider one. Each family's grid is fixed before its dev run, and its dev pick is frozen before the holdout.

### S1: late breakout (T1)
- Registered: R-D2.
- Exploratory dev cells: spread at trigger ≤ 3¢; trigger before vs inside the last 30 s (TWAP phase); 15m with the last 60/180 s; ETH/SOL.

### S2: momentum / Binance taker (T5, T6, T7)
- Registered: R-D1.
- Exploratory: Coinbase / Deribit triggers (after Phase 0 feeds have ≥ 3 days); limit price from the fresh book vs the seen ask; `multi` mode.

### S3: fast maker family (T2, T9)
- **Grid (~500 configs):**
  - quote: join / improve 1 tick;
  - single token or pair (both tokens, pair-cost cap 0.97 / 0.99);
  - pull triggers: Binance ≥ 1 or 2 bp in 250 ms or 1 s; + Coinbase / Deribit; + sibling-book sweep; + own-book sweep on the other token;
  - re-post after 0 / 250 ms / 1 s of quiet;
  - skip the closing TWAP window or not;
  - inventory cap 5 / 25 / 100 shares per side;
  - start ≥ 5 / 60 s into the window.
- Request budget ≤ 30 orders+cancels/s total (Standard tier), so only BTC 5m and 15m at first.
- **Dev pass (`pess` queue):** dev pick's 5 s markout per fill > 0 excluding rebate, and net ¢/$ including rebate with CI lower bound > 0, ≥ $5/day at 5 shares.
- **Holdout:** same conditions on 11-21..11-27.
- **Kill:** best dev 5 s markout under `prop` < −1¢/share (the same kill line as quoter v2) → close the maker family on Polymarket.
- `front`-only passes mean QUEUE-ONLY again → go straight to the Phase 4 live test, which is the only arbiter of queue position.

### S4: TWAP-aware fair value (T3, T8)
- **Model** (Brownian approximation, σ from realized 1 s Chainlink/Binance returns; W = 30 s for 5m, 60 s for 15m; τ = time left):
  - **τ ≥ W:** closing average A ~ N(S_t, σ²(τ − W) + σ²W/3).
  - **τ < W:** with e = W − τ seconds averaged so far at partial mean R:
    - A ~ N((e·R + τ·S_t)/W, σ²τ³/(3W²)).
    - The outcome locks much earlier than under a snapshot.
  - **Opening reference:** per Phase 0 item 4. If it's still forming, model it the same way.
  - p_up = P(A ≥ ref).
- **Step 1 (calibration, dev):** reliability of the book mid vs the model by τ bucket (300–60 s, 60–30 s, last 30 s), against snapshot fair. Fit only a σ scale.
- **Step 2 (rules, frozen after step 1):**
  - taker: buy when model − ask − fee ≥ θ at the Dublin landing time;
  - certainty variant: last W seconds, model ≥ 0.97, ask ≤ 0.97;
  - maker: skew T2 quotes by model − mid.
- Needs ≥ 3 days of recorded TWAP / Chainlink feed. Earliest read about Nov 18.

### S5: Polymarket-internal lead-lag (T4)
- Only if the atlas shows laggard books still stale at leader + 64 ms in ≥ 30% of events.
- Rule: leader mid moves ≥ x¢ within 200 ms and the laggard hasn't → take the laggard at ≤ its spot-implied fair + cap (strikes differ, so convert through the S4 model).

### S6: quick re-scans (T11, T12)
One pass each on dev days with the gates in §2.

---

## 6. Phase 4: live calibration at minimum size (needs your go-ahead; from about Nov 18)

- **Maker fill test:** S3's leading config on BTC 5m, 5 shares, post-only, both tokens.
  - It measures our real queue position (our order's fills vs the prints at our price), fill rate, markout and request load.
  - It decides `pess` vs `prop` vs `front`, which is what every maker result hinges on.
  - Risk cap $20/day, $150 total.
- **Taker probe:** only if R-D1 or R-D2 is positive after 7 days. 5 shares; compare live fills with the shadow's.
- **Halt rules as usual:** stop on `ambiguous_submission`, `missing_fill`, `ledger_rejected_fill`, `negative_cash`, or any foreign order cancelled.

---

## 7. Timeline and decision points

| Date (UTC) | Step | Decision |
|---|---|---|
| **Nov 14, before 00:25** | R-D1 / R-D2 registered (this doc); add the breakout cron and S3 sync on Dublin | — |
| Nov 15 | Phase 0: params, settlement spec, recorder extensions, order probe (if keys) | Correct the latency budget |
| Nov 15–17 | `speed_atlas.py`, `dsim.py` + V1/V2/V3 | Which taker families stay alive |
| Nov 16 | Lighter arb holdout read (Tokyo) | Live probe or close |
| Nov 18–20 | S3 dev, S4 calibration + rule freeze, S5 if alive, S6 | Freeze dev picks |
| Nov 18 | Live maker fill test starts (if approved) | Queue model calibration |
| Nov 21 | Two-sided registered reads (A/B/C/v2) as planned | Context for S3 |
| Nov 21–27 | Holdout for S3 / S4 / S5 picks | Pass → 14-day frozen shadow or live small |
| Nov 29 | R-D1 / R-D2 reach 14 days | Pass / kill as registered |

## 8. Ways it can still fail (and what each would tell us)
- **The atlas shows the stale ask is gone by 160 ms** on almost every Binance move: the Binance-taker race belongs to private routes. Close T5/T6 unless `fastroute` makes it pay after the route's cost.
- **Makers pass only under `front`, and the live test shows we're rarely first:** queue priority goes to whoever was there before us (possibly Polymarket-colocated makers in eu-west-2). The next lever is colocation itself, priced from the live test.
- **The TWAP model agrees with the book:** makers already model the TWAP. Close T3, keep T8 only if alt books lag.
- **All of the above:** speed alone doesn't open an edge on Polymarket up/down. That leaves venue choice (Predict.fun from the shortlist) as the next branch.

## Code (to build, branch `research/dublin-retest` from `research/shadow-trades`)
- `speed_atlas.py`: atlas.
- `dsim.py`: simulator; `test_dsim.py` (V1).
- `strat_*.py`: one module per family, as signal functions only.
- `twap_fair.py`: S4 model.
- `order_probe.py`: Phase 0 item 6, post-only at 1¢ only.
- Recorder changes in `shadow_rec.py`: levels, Coinbase, Deribit, TWAP topics.
- Outputs in `~/dublin-retest/`.
