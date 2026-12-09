# Dublin overnight 2026-12-08 → 09: strategy sweep, wallet scout, three shadows

_Status: FINAL. Ran 2026-12-08 23:05 → 2026-12-09 08:00 UTC, unattended (last update 2026-12-09 07:36 UTC). Box `ip-172-31-25-97` (the recorder box; no `~/rd3-alt`). Brief: `briefs/brief-1208-overnight-dublin.md` on `claude/project-thread-zxae5w`. Built by `d/build_report.sh` from `reports/dublin/parts/` and `reports/dublin/tables/`._

## 1. First lines
- **In one line:** nothing tested tonight is deployable; about 600 cells across 15 frozen plans, and every result that looked good was explained by the market's drift once tested on other months.
- **Shadows running, all three `SUB-BAR` (no rule passed its bar):** `dt1-SUB-BAR` (Deribit-implied touch probability vs Polymarket daily touch markets; since 12-09 01:14 UTC), `dv1-SUB-BAR` (the same for the daily "above K" markets; since 00:30), `w3-SUB-BAR` (cheap side ≤ 10¢, BTC/ETH 15m; since 00:30). They run in `tmux -L research`, session `shadows`, one window each; a reboot stops them. First read on or after 12-17. See §4b and `docs/shadows.md`.
- **The one lead, and its size: DT1.** On the daily touch markets, buying where the option-implied touch probability is ≥ 5¢ away from the Polymarket price made +24.5¢/share [+2.7, +41.8] on the November validation (38 trades), but that was dip buying while BTC fell 30%. On the flat two months before, registered and read once, the same rule made **+3.9¢ [−0.25, +8.0] on 257 trades**: it fails the bar. The first hours of real quotes show touch markets 1–2¢ wide at the median and 3–7¢ in the widest third, which eats most of that. It stays a `SUB-BAR` shadow to be measured at the real ask.
- **A pattern I chased and closed:** in the Sep–Dec samples upside outcomes looked overpriced by 4–6¢ (buying No on every "above K" market made +4.5 to +8.5¢). Tested out of sample on June–August with a parameter-free rule, it loses 3.2¢ [−9.2, +2.9] on 157 trades. It was drift, not a bias (§5, D7).
- **Deployable on Lighter now: nothing.** Binaries: every family is closed by an existing result (§2). Perps: the two ideas Dublin could test with public data both fail at dev. The Binance-burst signal has +0.1 to +0.5 bp of continuation after a 1 s entry delay against 2–10 bp of cost (D2P, 0 of 24 cells). Funding carry with one leg on Lighter earns 0.4–3.7% a year gross per leg at dev and is negative after rebalancing costs (D3F, 0 of 24 cells).
- **Top 3 for 12-14:** (1) R-D3 BTC 8 bp: keep the paper arm running through the cut-over, then a 5-share live test; (2) R-D3 BTC 4 bp, same procedure; (3) Lighter × Polymarket arb > 4¢ with the Polymarket leg re-measured. The engine switch is reported by news sites only; Polymarket's own pages confirm three small API changes for 12-14 and say nothing about the 150 ms taker delay (see `2026-12-08-nex-retest-list.md`).
- **Operator, read this first: the recorders wrote nothing from 2026-12-05 14:00 UTC to 2026-12-08 22:54 UTC, and the wallet census has been off since 2026-12-01 20:00 UTC and is still not writing.**
  - `~/shadow-rec` and `~/feeds-rec` hold 11-14..12-04 and 12-05 up to 13:59 UTC. 12-06 and 12-07 are empty. 12-08 starts at 22:54 UTC, when `updown-rec` and `feeds-rec` were restarted. The root disk is now 145 GB with 88 GB free (the box doc says 58 GB), so I take it the disk filled and was enlarged tonight.
  - `feeds-rec` has recorded only `pmbook` since 11-30 14:00 UTC: no `twap60`, no `chainlink`. That is the day Polymarket changed its reference-price stream (docs changelog 11-30: "price subscriptions require an explicit provider", and Chainlink-served ones need a Chainlink API key). **H1 (1h/4h) uses `twap60` for settlement and has had none for 9 days of its dev window**; `feeds_rec.py` needs the new subscription format (a code change for the operator; I did not touch the service). Gamma's `priceToBeat` / `finalPrice` can backfill settlement, not the path.
  - `updown-act`: last census file is 12-01 hour 19. The process (started 12-07 11:15) is connected and counts trades (`msgs=818k`) but logs `rows=0` every minute. Rule 3 forbids me to restart it. **Command: `sudo systemctl restart updown-act`, then check that `~/shadow-rec/$(date -u +%F)/act-*.bin` grows.**
  - The R3T holdout (11-30..12-13) loses about 3.4 of its 14 days to the gap.

## 2. Part A: can anything be deployed on Lighter?

**Answer: no.** Binaries: no, and nothing new to test from Dublin. Perps: no on the two ideas tested tonight; three perp ideas need Tokyo data and have low priors.

Lighter facts used (docs.lighter.xyz, fetched 12-08; API `orderBooks` checked from this box): standard account 0 maker / 0 taker fee with **300 ms taker latency and 300 ms cancel latency**; premium account taker 2.8 bp, maker 0.4 bp, taker latency 140 ms, cancels and post-only with no added latency. Hyperliquid base tier: taker 4.5 bp, maker 1.5 bp. Lighter binaries: 0.01·p(1−p).

Cause codes: **S** speed (someone reacts faster than our order lands), **Q** queue position, **C** calibration (the price already contains the information), **F** fees/spread larger than the edge, **K** capacity. "Binaries" = Lighter 15m/1h up/down; "perps" = Lighter perpetuals.

| # | Family (ledger) | Mechanism | Killed on Polymarket by | Same cause on Lighter binaries? | On Lighter perps? | Data that would settle it | Verdict |
|---|---|---|---|---|---|---|---|
| 1 | R-D3 Binance-burst taker (BTC 5m; 2/4/8 bp arms) | Buy the favoured side after a Binance move, before the quote moves | S: order processed ~1 s after send; live fills are the losing half (−4.3¢ vs paper +6.15¢) | Yes, worse: taker IOCs held ~160 ms while premium makers cancel in 0 ms. LR3 closed at K1 (upper bound −3.89¢ with no latency at all) | The signal itself tested tonight (D2P): continuation after 1 s is +0.1 to +0.5 bp gross, cost 2–10 bp | Done (LR3; D2P dev, 16 days) | **dead on Lighter** (binaries and perps) |
| 2 | R3T late tail from R-D3 (60–120 s left, ask 10–30¢) | Same trigger, cheap side late | Open (holdout ≥ 12-14); same fill model that failed live | Lighter has no 5m; late 15m favourite/cheap side already closed (LF1, CS1) | n/a (no expiry) | — | **dead on Lighter** |
| 3 | R-D1 momentum taker | Binance ≥ 2 bp / 5 s, follow | C + S (−0.96¢) | Yes: TL1 trend ladder, 0 of 1,020 cells | Momentum at 5 s–5 min on the perp: D2P says no (0 of 24 cells) | Done | **dead on Lighter** |
| 4 | R-D2 late breakout | Last 60 s, first ask to X¢ | S (latency-bound) | Yes (taker hold) | n/a | — | **dead on Lighter** |
| 5 | Lead-lag fair-value taker | Fair value from Binance, take stale quotes | S (+$440 → −$26 at 250 ms) | Yes: S5 stale-quote taker and LR3 closed; Lighter makers reprice before a held taker matches | Perp version = latency arb Binance → Lighter perp: a held taker against 0 ms cancels, by design unwinnable for a standard account | Lighter perp book + Binance at ms resolution (Tokyo only) | **dead on Lighter** binaries; perps **needs Tokyo** (expected dead) |
| 6 | F3/F3i fast maker, join-maker with alt pull | Rest at the touch, pull on a move | Q + S: joined bids lose 1.1–1.4¢ in the first second | L1 fast-pull maker: dev +3.50¢, holdout −1.96¢ even with 0 ms cancels | Perp market making needs premium latency and inventory funding; not answerable from Dublin | Lighter perp book and trades, own-order latency (Tokyo, premium account) | binaries **dead**; perps **needs Tokyo** |
| 7 | F7/F7i improve-maker with alt-book pulls (R-D4/R-D5) | Improve the bid, pull when the alts' books move | S + Q (live 0.00 markout, −1.4¢/share) | Lighter has BTC/ETH binaries only and thin books; L1 covers the pull logic | n/a | — | **dead on Lighter** |
| 8 | F1 follow-on taker, F2 wallet front-running, F6 timed bursts, F5 imbalance, F4 15m after 5m print | React to prints / flow | S + C | No public wallet stream on Lighter beyond account ids; flow signals in LF1/TL1 grids added nothing | Order-flow imbalance on perps is a known HFT signal: speed-bound | Lighter perp trades with account ids (Tokyo) | **dead on Lighter** binaries; perps **needs Tokyo**, low prior |
| 9 | Level map, final-minute favourites, late dump, M2 final-minute tail, OhioAI late tail | Price level / time-left calibration | C (win rate = ask within 1–2 pts) | Partly different: Lighter favourite is *over*priced at the ask (−1.3 to −5.4¢), 20–40¢ side slightly under (+2.3¢ snapshot) but the first-touch rule keeps +0.65¢ [−0.95, +2.36] (CS1, under the bar) | n/a | A longer CS1 sample (Tokyo recorder, ≥ 30 days) | **dead on Lighter** at current sample; CS1 is the only binary cell above zero and it is not significant |
| 10 | Favourite ladder + take-profit (LT1), favourite flips, bids below the best bid, run-confirm | Resting ladders | Q + C (11,232 cells negative) | Yes (TL1, Lighter flip maker closed) | Grid/ladder on perps is short volatility with no edge source | — | **dead on Lighter** |
| 11 | Same-token round trip, paired-token gap, martingale both sides, two-sided quoter | Capture the spread / pair < $1 | Q (pass only with queue-front fills) | Yes; Lighter spread 4¢ median but fills are adversely selected (hedged maker closed) | n/a | — | **dead on Lighter** |
| 12 | Cross-asset pairs, sibling 15m/5m, two legs that never communicate, fav-hedge | Relative value between related binaries | C + F | Lighter analogue is HP1 (1h vs last 15m): identity holds 1,502/1,502 hours, but no pair under $1.02 in 10 dry-run asset-hours | n/a | HP1 forward dev (8 full days from 12-05, Tokyo) | **needs Tokyo** (HP1, already running there) |
| 13 | Candle count, reversal dip, bet-again, BTC spot overlay, regime blocks, Coinbase/Deribit lead | Conditioning on history / other feeds | C | Yes, same underlying and same settlement logic | Perp analogue = short-horizon return predictability from public features: none at 5 s–5 min in D2P; nothing else tested | — | **dead on Lighter** |
| 14 | Wallet copies (OhioAI, 0x239e, D1 list) | Copy a profitable wallet with our delay | S + Q (queue edge ~8 ms) | Lighter exposes account ids in trades; makers 712772 / 763239 are the fast ones, same problem | Copying perp accounts with delay: no data here | Lighter trades with account ids (Tokyo) | **dead on Lighter** binaries; perps not assessed (**needs Tokyo**) |
| 15 | Lighter × Polymarket arb > 4¢, PF1 | Cross-venue pair | S: the Polymarket leg corrects 7.5–9¢ within the ~1 s processing | The Lighter leg worked (83–87% at 0 slippage). The Polymarket leg is the problem, so it is a Part B item, not a Lighter one | n/a | Re-test after 12-14 | **needs Tokyo + new Polymarket backend** (Part B) |
| 16 | Pascal × Polymarket | Cross-venue | K (≤ 2 attempts/day) | n/a | n/a | — | dead (capacity) |
| 17 | One-touch MM, 1h/4h TWAP series (H1), Lighter 1h (TL1H) | Open recorders | open | TL1H dev after 12-20 on Tokyo | n/a | Recorders running | **needs Tokyo** (TL1H), read dates unchanged |
| 18 | Funding / basis carry (new, Part D3) | Collect funding differences between Lighter, Hyperliquid, Binance perps, delta-neutral | not tested before | n/a | Not latency-bound; public funding history decides it | Funding history of the three venues (public REST) | **test** → see D3 |

**The numbers that decide it**
- **Binaries:** LR3 upper bound −3.89¢/share with no latency and no competition (K1, Tokyo 12-03); L1 maker holdout −1.96¢ with 0 ms cancels; TL1 0 of 1,020 cells; CS1 +0.65¢ [−0.95, +2.36]. Nothing clears +1¢.
- **Perps, burst continuation (D2P, dev 11-14..29, Binance USD-M as the price proxy, entry 1 s after the signal):** best cell with ≥ 150 signals: BTC 8 bp, 5 s hold, +0.49 bp gross [+0.20, +0.77]. Cost: about 2 bp on a Lighter standard account (spread only), 5.6 bp + spread on premium, 10 bp on Hyperliquid. 0 of 24 cells. Validation not opened.

| asset | M bp | H s | n | sig/day | gross bp | 90% CI | win | net HL | net Lighter | days+ (Lighter) | clears HL / LT |
|---|---|---|---|---|---|---|---|---|---|---|---|
| btc | 4 | 5 | 14553 | 910 | +0.11 | [+0.03, +0.19] | 48.4% | -9.89 | -1.89 | 0% | no/no |
| btc | 4 | 30 | 14553 | 910 | +0.11 | [-0.06, +0.27] | 48.1% | -9.89 | -1.89 | 0% | no/no |
| btc | 4 | 60 | 14553 | 910 | +0.12 | [-0.14, +0.37] | 48.4% | -9.88 | -1.88 | 0% | no/no |
| btc | 4 | 300 | 14548 | 909 | -0.16 | [-0.88, +0.59] | 48.1% | -10.16 | -2.16 | 6% | no/no |
| btc | 8 | 5 | 2178 | 136 | +0.49 | [+0.20, +0.77] | 50.0% | -9.51 | -1.51 | 6% | no/no |
| btc | 8 | 30 | 2178 | 136 | +0.07 | [-0.56, +0.66] | 47.4% | -9.93 | -1.93 | 12% | no/no |
| btc | 8 | 60 | 2178 | 136 | -0.32 | [-1.25, +0.59] | 47.6% | -10.32 | -2.32 | 12% | no/no |
| btc | 8 | 300 | 2176 | 136 | -0.82 | [-3.43, +1.75] | 45.4% | -10.82 | -2.82 | 12% | no/no |
| btc | 16 | 5 | 276 | 17 | +0.26 | [-0.92, +1.35] | 49.6% | -9.74 | -1.74 | 25% | no/no |
| btc | 16 | 30 | 276 | 17 | -2.99 | [-4.98, -1.03] | 42.8% | -12.99 | -4.99 | 19% | no/no |
| btc | 16 | 60 | 276 | 17 | +0.17 | [-4.34, +5.07] | 45.3% | -9.83 | -1.83 | 19% | no/no |
| btc | 16 | 300 | 276 | 17 | -1.71 | [-9.41, +6.79] | 45.3% | -11.71 | -3.71 | 31% | no/no |
| eth | 4 | 5 | 24372 | 1523 | +0.10 | [+0.02, +0.18] | 48.5% | -9.90 | -1.90 | 0% | no/no |
| eth | 4 | 30 | 24372 | 1523 | +0.24 | [+0.02, +0.45] | 48.6% | -9.76 | -1.76 | 0% | no/no |
| eth | 4 | 60 | 24372 | 1523 | +0.11 | [-0.20, +0.38] | 48.5% | -9.89 | -1.89 | 0% | no/no |
| eth | 4 | 300 | 24357 | 1522 | +0.15 | [-0.70, +0.99] | 47.9% | -9.85 | -1.85 | 19% | no/no |
| eth | 8 | 5 | 4091 | 256 | +0.18 | [-0.11, +0.48] | 47.7% | -9.82 | -1.82 | 0% | no/no |
| eth | 8 | 30 | 4091 | 256 | -0.09 | [-0.59, +0.41] | 46.9% | -10.09 | -2.09 | 6% | no/no |
| eth | 8 | 60 | 4091 | 256 | -0.23 | [-0.89, +0.41] | 46.8% | -10.23 | -2.23 | 6% | no/no |
| eth | 8 | 300 | 4090 | 256 | +0.44 | [-2.73, +3.75] | 46.2% | -9.56 | -1.56 | 19% | no/no |
| eth | 16 | 5 | 611 | 38 | +0.19 | [-0.97, +1.33] | 47.8% | -9.81 | -1.81 | 25% | no/no |
| eth | 16 | 30 | 611 | 38 | +0.28 | [-1.73, +2.48] | 45.2% | -9.72 | -1.72 | 19% | no/no |
| eth | 16 | 60 | 611 | 38 | +3.21 | [-0.66, +7.54] | 47.6% | -6.79 | +1.21 | 31% | no/no |
| eth | 16 | 300 | 611 | 38 | +4.07 | [-6.09, +15.29] | 45.7% | -5.93 | +2.07 | 38% | no/no |

- **Perps, funding carry (D3F, dev 2026-08-01..10-31, hourly funding from the three venues' public APIs):** mean funding was Lighter +5.6 to +7.9% a year, Hyperliquid +7.6 to +8.6%, Binance +4.0 to +5.9%. The differentials flip sign too often to harvest: the best cell that is in position ≥ 30 days nets +0.5% a year on gross notional (BTC, Lighter vs Binance, 168 h look-back). 0 of 24 cells. Validation not opened.

levels (mean APR over the split):
  BTC {'lt': '+7.9%', 'hl': '+8.6%', 'bn': '+5.9%'} hours {'lt': 2202, 'hl': 2208, 'bn': 2208}
  ETH {'lt': '+6.9%', 'hl': '+8.5%', 'bn': '+4.6%'} hours {'lt': 2202, 'hl': 2208, 'bn': 2208}
  SOL {'lt': '+5.6%', 'hl': '+7.6%', 'bn': '+4.0%'} hours {'lt': 2202, 'hl': 2208, 'bn': 2208}

| asset | pair | L h | T APR | days in position | flips | gross APR per leg-$ | net APR per leg-$ | net APR on $2 gross | daily 90% CI lower (bp/day) | days+ | clears |
|---|---|---|---|---|---|---|---|---|---|---|---|
| BTC | Lighter-hl | 24 | 0% | 91 | 75 | +1.5% | -16.7% | -8.3% | -5.82 | 54% | no |
| BTC | Lighter-hl | 24 | 10% | 3 | 4 | +0.3% | -87.3% | -43.7% | -6.03 | 0% | no |
| BTC | Lighter-hl | 168 | 0% | 85 | 25 | +0.4% | -6.1% | -3.0% | -2.47 | 51% | no |
| BTC | Lighter-hl | 168 | 10% | 0 | 0 | – | – | – | – | – | no |
| BTC | Lighter-bn | 24 | 0% | 91 | 75 | +2.3% | -17.4% | -8.7% | -6.13 | 55% | no |
| BTC | Lighter-bn | 24 | 10% | 5 | 6 | +6.3% | -41.2% | -20.6% | -8.49 | 0% | no |
| BTC | Lighter-bn | 168 | 0% | 85 | 5 | +2.3% | +0.9% | +0.5% | -0.25 | 75% | no |
| BTC | Lighter-bn | 168 | 10% | 0 | 0 | – | – | – | – | – | no |
| ETH | Lighter-hl | 24 | 0% | 91 | 55 | +2.2% | -11.1% | -5.6% | -4.06 | 62% | no |
| ETH | Lighter-hl | 24 | 10% | 6 | 10 | +5.8% | -59.9% | -30.0% | -8.07 | 0% | no |
| ETH | Lighter-hl | 168 | 0% | 85 | 21 | +1.7% | -3.7% | -1.9% | -1.78 | 64% | no |
| ETH | Lighter-hl | 168 | 10% | 0 | 0 | – | – | – | – | – | no |
| ETH | Lighter-bn | 24 | 0% | 91 | 77 | +2.2% | -17.9% | -9.0% | -6.40 | 62% | no |
| ETH | Lighter-bn | 24 | 10% | 0 | 0 | – | – | – | – | – | no |
| ETH | Lighter-bn | 168 | 0% | 85 | 13 | +2.0% | -1.7% | -0.8% | -1.16 | 69% | no |
| ETH | Lighter-bn | 168 | 10% | 0 | 0 | – | – | – | – | – | no |
| SOL | Lighter-hl | 24 | 0% | 91 | 85 | +3.7% | -16.9% | -8.4% | -5.98 | 51% | no |
| SOL | Lighter-hl | 24 | 10% | 9 | 8 | +25.5% | -2.1% | -1.1% | -5.22 | 44% | no |
| SOL | Lighter-hl | 168 | 0% | 85 | 17 | +2.5% | -1.9% | -0.9% | -1.41 | 56% | no |
| SOL | Lighter-hl | 168 | 10% | 8 | 2 | +9.5% | +3.5% | +1.8% | -0.64 | 25% | no |
| SOL | Lighter-bn | 24 | 0% | 91 | 81 | +3.4% | -17.8% | -8.9% | -6.45 | 59% | no |
| SOL | Lighter-bn | 24 | 10% | 13 | 15 | +19.1% | -27.6% | -13.8% | -7.37 | 31% | no |
| SOL | Lighter-bn | 168 | 0% | 85 | 13 | +3.4% | -0.2% | -0.1% | -0.90 | 65% | no |
| SOL | Lighter-bn | 168 | 10% | 7 | 2 | +4.0% | -3.5% | -1.8% | -2.47 | 29% | no |

**Tokyo brief:** one, `briefs/tokyo-lp1.md` (draft, not run): a 48-hour recording of Lighter BTC/ETH perp books beside Binance and a single table with a kill ladder, covering rows 5, 6, 8 and 14 together. `~/lighter-data` holds the binaries only, so each of those rows starts with a recorder, not a test. With a 300 ms (standard) or 140 ms (premium) taker hold against 0 ms maker cancels, and with D2P showing the signal has no value of its own, I rate it below every 12-14 re-test. HP1 and TL1H already have frozen plans on Tokyo.

## 3. Part B: re-test list for the new backend

Full list, sources and the day-0 checklist: **`reports/dublin/2026-12-08-nex-retest-list.md`**.

- **What is confirmed for 12-14** (Polymarket changelog, 11-11): `associate_trades` deprecated on order and trade responses; `GET /data/orders` needs `market` with `asset_id`; `GET /orders` loses the `asset_id` / `token_id` filters.
- **What is reported but not confirmed by Polymarket:** the "Nex" engine goes live 12-14 06:00–08:00 UTC with a 2 h trading pause; sandbox p99 order latency 1,392 ms → 6.8 ms, cancel 716 ms → 3.9 ms. Polymarket "will evaluate" whether to keep the taker delay.
- **The taker delay is 150 ms today** (changelog 09-04) and no source says it changes. Our ~1 s send→ack at signal time is therefore mostly engine queueing, which is what Nex is reported to remove. Faster cancels help makers pull inside the 150 ms hold, so the net effect on a taker is open.
- **Order of re-tests:** R-D3 BTC 8 bp, R-D3 BTC 4 bp, Lighter × Polymarket arb, R3T holdout read, PF1, lead-lag taker, R-D2, M2 tail, F7i, join-maker, one-touch MM. Calibration deaths are listed separately there.

## 4. Part C: wallet scout

**Census.** Local `updown-act` rows 11-14 09:22 → 12-01 19:59 UTC (the recorder stopped there): 28.3M participant rows, 36,684 wallets, 5m and 15m up/down on BTC, ETH, SOL, XRP, DOGE. Winners for all 39,865 recorded markets from Gamma. P&L per row = (win − price)·size for buys, (price − win)·size for sells, minus the fee the stream reports for the taker. All wallets together: −$2.27M, equal to the $2.28M of fees. 1h/4h, daily and weekly markets are not in the local census; the public v2 leaderboard (`/v2/leaderboard?category=crypto`) ranks equity change and is led by low-volume directional accounts, so it was cached but not used for the queue.

**Filter:** ≥ 300 trades, ≥ 10 active days, ≥ 60% of days positive, P&L > 0, largest single market ≤ 20% of P&L. 543 wallets qualify. Already dissected wallets removed (OhioAI, `0x239e726f`, `0xc387c2a4`, `13c621`, the D1 list). Queue: `scout/queue.csv`.

wallets 36684 with pnl>0 9509 total pnl all wallets -2271289 fees 2275858
qualify 543
| rank | wallet | P&L $ | trades | $ traded | ¢/$ | taker share | taker P&L $ | days | days + | top market share | best day share | segments (share of $ / P&L) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 0x7d211801a1… | 67,206 | 2,001 | 864,735 | +7.77 | 100% | 67,206 | 17 | 65% | 18% | 58% | btc5:93%/+65406 |
| 2 | 0x3725d52f3c… | 44,795 | 74,726 | 2,341,781 | +1.91 | 2% | 6,848 | 18 | 67% | 3% | 23% | btc5:77%/+35512 btc15:22%/+7018 |
| 3 | 0x0dbd0e1d59… | 37,842 | 47,839 | 1,247,138 | +3.03 | 42% | 24,113 | 18 | 72% | 4% | 31% | btc15:36%/+13416 btc5:22%/+7351 eth15:16%/+3971 eth5:11%/+1234 |
| 4 | 0x32ed2e546b… | 34,283 | 76,909 | 2,413,792 | +1.42 | 2% | 2,508 | 18 | 78% | 4% | 27% | btc5:77%/+33257 btc15:22%/-459 |
| 5 | 0xc2ad03f79c… | 25,167 | 77,550 | 2,420,720 | +1.04 | 2% | -936 | 18 | 61% | 4% | 36% | btc5:79%/+19586 btc15:20%/+3417 |
| 6 | 0xc53375ff94… | 24,487 | 405,069 | 3,275,374 | +0.75 | 42% | -3,824 | 18 | 89% | 2% | 17% | btc5:100%/+24487 |
| 7 | 0xa7349eac18… | 21,907 | 56,197 | 814,126 | +2.69 | 0% | 0 | 18 | 67% | 4% | 42% | btc5:100%/+21907 |
| 8 | 0x949ff46ebb… | 20,770 | 431,860 | 2,220,962 | +0.94 | 0% | 0 | 18 | 72% | 4% | 32% | btc5:100%/+20770 |
| 9 | 0x56f609c609… | 19,530 | 127,479 | 947,283 | +2.06 | 0% | 0 | 18 | 78% | 4% | 27% | btc5:100%/+19530 |
| 10 | 0x0ca4e9d27f… | 17,927 | 187,527 | 1,553,222 | +1.15 | 37% | -3,465 | 18 | 72% | 2% | 21% | btc5:100%/+17927 |
| 11 | 0xe29042f5d9… | 17,457 | 242,138 | 1,572,043 | +1.11 | 4% | -4,282 | 18 | 89% | 8% | 19% | btc5:76%/+13680 btc15:24%/+3777 |
| 12 | 0x28703e7ea9… | 16,788 | 187,735 | 1,470,932 | +1.14 | 0% | 0 | 13 | 69% | 3% | 47% | btc5:100%/+16788 |
| 13 | 0x484e5213d4… | 15,404 | 23,319 | 306,164 | +5.03 | 0% | 0 | 18 | 78% | 7% | 49% | btc5:100%/+15404 |
| 14 | 0x280e296e5f… | 14,836 | 40,829 | 472,622 | +3.14 | 0% | 0 | 18 | 89% | 7% | 20% | btc5:100%/+14836 |
| 15 | 0x855e484854… | 13,887 | 40,668 | 481,507 | +2.88 | 0% | 0 | 18 | 78% | 7% | 17% | btc5:100%/+13887 |
| 16 | 0x576b0696fd… | 12,525 | 84,846 | 1,708,817 | +0.73 | 82% | 8,874 | 18 | 78% | 8% | 36% | btc15:60%/+1944 btc5:24%/+8048 eth5:16%/+2533 |
| 17 | 0xd84403efd5… | 11,881 | 103,378 | 886,591 | +1.34 | 42% | 3,706 | 18 | 67% | 3% | 24% | btc5:88%/+11515 eth5:12%/+366 |
| 18 | 0x29efa7c259… | 11,142 | 76,782 | 1,159,133 | +0.96 | 0% | 0 | 18 | 89% | 8% | 27% | btc5:100%/+11142 |
| 19 | 0x764fd57b0b… | 10,873 | 124,897 | 1,246,388 | +0.87 | 22% | -19,938 | 18 | 67% | 19% | 28% | btc5:100%/+10873 |
| 20 | 0xf3326d8fc3… | 10,856 | 40,418 | 480,174 | +2.26 | 0% | 0 | 18 | 67% | 7% | 29% | btc5:100%/+10856 |
| 21 | 0x3048d65321… | 10,420 | 72,651 | 530,289 | +1.96 | 22% | 1,267 | 18 | 83% | 3% | 22% | btc5:100%/+10420 |
| 22 | 0x80eff2fa78… | 10,373 | 118,134 | 803,313 | +1.29 | 0% | 0 | 18 | 94% | 3% | 13% | btc15:58%/+4852 eth5:42%/+5521 |
| 23 | 0xe1e556d1de… | 10,200 | 95,222 | 469,994 | +2.17 | 0% | 0 | 18 | 100% | 1% | 14% | eth15:26%/+3774 xrp5:25%/+1643 sol5:24%/+2534 xrp15:13%/+619 sol15:12%/+1630 |
| 24 | 0x18c18e0c8c… | 10,125 | 292,746 | 2,525,078 | +0.40 | 1% | -873 | 18 | 72% | 4% | 35% | btc5:85%/+7160 btc15:15%/+2966 |
| 25 | 0x2011550a8f… | 10,122 | 36,680 | 377,220 | +2.68 | 0% | 0 | 18 | 83% | 3% | 17% | btc5:100%/+10122 |
| 26 | 0x409add9d9f… | 9,072 | 1,413 | 168,496 | +5.38 | 54% | 9,877 | 18 | 78% | 5% | 33% | btc5:83%/+7735 eth5:14%/+1978 |
| 27 | 0xdfb24e971c… | 8,731 | 8,833 | 71,304 | +12.24 | 22% | 8,868 | 18 | 89% | 13% | 31% | btc5:38%/+2798 eth5:23%/+325 btc15:16%/+1863 sol5:10%/+1281 |
| 28 | 0x8277535072… | 8,684 | 129,922 | 690,439 | +1.26 | 1% | -162 | 14 | 79% | 9% | 34% | btc5:92%/+8892 btc15:8%/-208 |
| 29 | 0xcd4a405712… | 8,584 | 121,003 | 802,546 | +1.07 | 0% | 0 | 18 | 100% | 2% | 13% | btc15:36%/+2047 eth15:34%/+2663 btc5:30%/+3874 |
| 30 | 0xe4a4ca44f6… | 8,532 | 66,135 | 679,073 | +1.26 | 35% | 769 | 18 | 72% | 3% | 30% | btc5:100%/+8532 |

skipped (already dissected) in the top 60: ['129246be', '239e726f']

**What the top wallets are.** Of the 147 wallets extracted (queue ranks 1–110, 22 from the taker-led list, three that fail only the 10-day rule, 14 from an ETH/alt-only ranking), about 70 are two-sided makers or maker-led pair builders, almost all on BTC 5m: they trade both sides of the same market, and their taker fills, where they have any, earn less than their maker fills or lose. Twenty are directional takers (all small), eleven are pair or final-seconds takers, the rest one-sided makers or mixed. Footprint of each:

| wallet | rank | P&L $ | taker share | maker ¢/$ | taker ¢/$ | buys / sells | both sides in | paired | median time left s (5m) | class |
|---|---|---|---|---|---|---|---|---|---|---|
| `0x82aad706` | taker list | 73,638 | 10% | +14.73 | +33.07 | 100% / 0% | 47% | 56% | 198 | mixed |
| `0x7d211801` | 1 | 67,206 | 100% | – | +7.77 | 100% / 0% | 2% | 2% | 211 | directional taker |
| `0x3725d52f` | 2 | 44,795 | 2% | +1.70 | +6.64 | 100% / 0% | 65% | 61% | 167 | two-sided maker (queue edge) |
| `0x0dbd0e1d` | 3 | 37,842 | 42% | +3.37 | +2.87 | 94% / 6% | 7% | 5% | 219 | mixed |
| `0x32ed2e54` | 4 | 34,283 | 2% | +1.38 | +2.30 | 100% / 0% | 66% | 62% | 170 | two-sided maker (queue edge) |
| `0xc2ad03f7` | 5 | 25,167 | 2% | +1.14 | -0.73 | 100% / 0% | 66% | 62% | 171 | two-sided maker (queue edge) |
| `0xc53375ff` | 6 | 24,487 | 42% | +1.99 | -0.21 | 100% / 0% | 99% | 88% | 181 | pair builder, maker-led (queue edge) |
| `0xa7349eac` | 7 | 21,907 | 0% | +2.69 | – | 0% / 100% | 81% | 47% | 169 | two-sided maker (queue edge) |
| `0x949ff46e` | 8 | 20,770 | 0% | +0.94 | – | 0% / 100% | 99% | 62% | 212 | two-sided maker (queue edge) |
| `0x56f609c6` | 9 | 19,530 | 0% | +2.06 | – | 0% / 100% | 73% | 31% | 120 | two-sided maker (queue edge) |
| `0x0ca4e9d2` | 10 | 17,927 | 37% | +2.89 | -0.43 | 100% / 0% | 96% | 84% | 160 | pair builder, maker-led (queue edge) |
| `0xe29042f5` | 11 | 17,457 | 4% | +1.48 | -4.33 | 100% / 0% | 96% | 86% | 226 | two-sided maker (queue edge) |
| `0x28703e7e` | 12 | 16,788 | 0% | +1.14 | – | 0% / 100% | 96% | 62% | 160 | two-sided maker (queue edge) |
| `0x484e5213` | 13 | 15,404 | 0% | +5.03 | – | 0% / 100% | 49% | 44% | 195 | two-sided maker (queue edge) |
| `0x280e296e` | 14 | 14,836 | 0% | +3.14 | – | 100% / 0% | 70% | 57% | 187 | two-sided maker (queue edge) |
| `0x855e4848` | 15 | 13,887 | 0% | +2.88 | – | 100% / 0% | 70% | 58% | 187 | two-sided maker (queue edge) |
| `0x576b0696` | 16 | 12,525 | 82% | +1.39 | +0.61 | 100% / 0% | 54% | 58% | 192 | pair taker (speed edge) |
| `0xd84403ef` | 17 | 11,881 | 42% | +2.08 | +0.75 | 100% / 0% | 82% | 77% | 132 | pair builder, maker-led (queue edge) |
| `0xcf0c7031` | taker list | 11,524 | 33% | -15.32 | +31.01 | 93% / 7% | 20% | 18% | 227 | mixed |
| `0x6abe7704` | taker list | 11,490 | 0% | +34.11 | +72.53 | 77% / 23% | 0% | 0% | 209 | one-sided maker |
| `0x29efa7c2` | 18 | 11,142 | 0% | +0.96 | – | 0% / 100% | 78% | 75% | 191 | two-sided maker (queue edge) |
| `0x764fd57b` | 19 | 10,873 | 22% | +3.12 | -7.72 | 100% / 0% | 98% | 85% | 154 | pair builder, maker-led (queue edge) |
| `0xf3326d8f` | 20 | 10,856 | 0% | +2.26 | – | 100% / 0% | 71% | 58% | 189 | two-sided maker (queue edge) |
| `0xee65685d` | taker list | 10,546 | 4% | +0.24 | -0.05 | 100% / 0% | 8% | 4% | 86 | one-sided maker |
| `0x3048d653` | 21 | 10,420 | 22% | +3.03 | +0.55 | 100% / 0% | 82% | 71% | 149 | pair builder, maker-led (queue edge) |
| `0x80eff2fa` | 22 | 10,373 | 0% | +1.29 | – | 100% / 0% | 98% | 85% | 154 | two-sided maker (queue edge) |
| `0xe1e556d1` | 23 | 10,200 | 0% | +2.17 | – | 0% / 100% | 92% | 83% | 160 | two-sided maker (queue edge) |
| `0x18c18e0c` | 24 | 10,125 | 1% | +0.44 | -5.28 | 29% / 71% | 100% | 89% | 205 | two-sided maker (queue edge) |
| `0x2011550a` | 25 | 10,122 | 0% | +2.68 | – | 100% / 0% | 74% | 56% | 186 | two-sided maker (queue edge) |
| `0x6630185d` | taker list | 9,869 | 12% | +17.84 | +12.73 | 100% / 0% | 40% | 40% | 135 | mixed |
| `0x409add9d` | 26 | 9,072 | 54% | -11.25 | +6.12 | 100% / 0% | 43% | 61% | 171 | mixed |
| `0xdfb24e97` | 27 | 8,731 | 22% | -0.53 | +19.52 | 100% / 0% | 35% | 8% | 177 | mixed |
| `0x82775350` | 28 | 8,684 | 1% | +1.29 | -5.16 | 100% / 0% | 83% | 63% | 218 | two-sided maker (queue edge) |
| `0xcd4a4057` | 29 | 8,584 | 0% | +1.07 | – | 100% / 0% | 96% | 85% | 180 | two-sided maker (queue edge) |
| `0xe4a4ca44` | 30 | 8,532 | 35% | +2.55 | +0.21 | 100% / 0% | 84% | 74% | 189 | pair builder, maker-led (queue edge) |
| `0x28cc505f` | 31 | 8,255 | 0% | +1.69 | – | 100% / 0% | 70% | 57% | 189 | two-sided maker (queue edge) |
| `0x778359f1` | 32 | 8,137 | 0% | +3.08 | – | 0% / 100% | 47% | 40% | 202 | two-sided maker (queue edge) |
| `0x9b040467` | 33 | 7,979 | 23% | +1.63 | -0.80 | 100% / 0% | 99% | 86% | 126 | pair builder, maker-led (queue edge) |
| `0xf548517c` | 34 | 7,908 | 3% | +1.15 | -2.34 | 100% / 0% | 69% | 81% | 107 | two-sided maker (queue edge) |
| `0x26d76c9b` | 35 | 7,533 | 0% | +7.34 | – | 100% / 0% | 37% | 27% | 183 | one-sided maker |
| `0x941743de` | 36 | 7,517 | 0% | +1.55 | – | 100% / 0% | 71% | 59% | 187 | two-sided maker (queue edge) |
| `0x51602be6` | 37 | 7,290 | 12% | +3.52 | +1.54 | 100% / 0% | 27% | 38% | 133 | mixed |
| `0xa64552f2` | 38 | 7,195 | 1% | +1.31 | -1.18 | 100% / 0% | 77% | 54% | 191 | two-sided maker (queue edge) |
| `0xb129a54d` | 39 | 7,080 | 0% | +1.48 | – | 100% / 0% | 71% | 58% | 192 | two-sided maker (queue edge) |
| `0xe8d68fd2` | 40 | 6,827 | 49% | +1.80 | +1.69 | 100% / 0% | 24% | 21% | 326 | mixed |
| `0x9590ab11` | 41 | 6,806 | 0% | +2.52 | – | 0% / 100% | 46% | 41% | 198 | two-sided maker (queue edge) |
| `0xbc1fc906` | 42 | 6,801 | 4% | +1.18 | +0.25 | 100% / 0% | 50% | 41% | 183 | two-sided maker (queue edge) |
| `0xcd30457c` | 43 | 6,788 | 0% | +1.77 | – | 61% / 39% | 80% | 61% | 181 | two-sided maker (queue edge) |
| `0x0ae4a8d6` | 44 | 6,589 | 10% | +0.57 | +1.80 | 46% / 54% | 87% | 77% | 177 | pair builder, maker-led (queue edge) |
| `0xc1b4bfdc` | 45 | 6,570 | 0% | +3.90 | – | 100% / 0% | 60% | 50% | 168 | two-sided maker (queue edge) |
| `0xd8f1fbe1` | 46 | 6,555 | 0% | +1.72 | +4.23 | 84% / 16% | 34% | 40% | 194 | one-sided maker |
| `0x998fc57b` | 47 | 6,392 | 0% | +2.39 | – | 100% / 0% | 60% | 49% | 187 | two-sided maker (queue edge) |
| `0x79a5ad32` | 48 | 6,333 | 0% | +1.30 | – | 100% / 0% | 91% | 74% | 153 | two-sided maker (queue edge) |
| `0xf074dc84` | 49 | 6,094 | 0% | +1.40 | – | 0% / 100% | 97% | 90% | 179 | two-sided maker (queue edge) |
| `0x7e531479` | 50 | 5,997 | 0% | +0.81 | – | 0% / 100% | 97% | 89% | nan | two-sided maker (queue edge) |
| `0xe419ed7a` | 51 | 5,863 | 13% | +6.03 | +6.67 | 100% / 0% | 5% | 3% | 457 | mixed |
| `0x19b38230` | 52 | 5,784 | 98% | +2.02 | +0.28 | 100% / 0% | 91% | 70% | 194 | pair taker (speed edge) |
| `0x06fb50e0` | 53 | 5,757 | 0% | +2.18 | – | 0% / 100% | 47% | 40% | 203 | two-sided maker (queue edge) |
| `0x3708cef9` | 54 | 5,673 | 0% | +1.19 | – | 100% / 0% | 71% | 58% | 192 | two-sided maker (queue edge) |
| `0x98e530ea` | 55 | 5,613 | 0% | +2.13 | – | 100% / 0% | 60% | 49% | 189 | two-sided maker (queue edge) |
| `0x2a54d7c9` | 56 | 5,380 | 0% | +1.51 | – | 83% / 17% | 36% | 41% | 194 | one-sided maker |
| `0x095fd7cc` | 57 | 5,314 | 50% | +3.36 | +1.97 | 100% / 0% | 72% | 70% | 164 | pair builder, maker-led (queue edge) |
| `0xf70c7732` | 58 | 5,306 | 0% | +1.82 | – | 98% / 2% | 12% | 13% | 416 | one-sided maker |
| `0x48ac40fc` | taker list | 5,278 | 21% | +0.19 | +0.62 | 100% / 0% | 16% | 6% | 109 | mixed |
| `0x4343e9a7` | taker list | 5,171 | 100% | – | +6.09 | 100% / 0% | 6% | 0% | 357 | directional taker |
| `0x2277c18f` | taker list | 5,123 | 100% | +0.89 | +0.21 | 100% / 0% | 0% | 0% | 23 | final-seconds taker (speed edge) |
| `0x57b86844` | 64 | 5,107 | 10% | +1.09 | +2.66 | 100% / 0% | 96% | 92% | 166 | two-sided maker (queue edge) |
| `0x02824266` | 65 | 5,080 | 0% | +1.95 | – | 100% / 0% | 60% | 49% | 190 | two-sided maker (queue edge) |
| `0x0220c836` | taker list | 4,952 | 0% | +1.43 | – | 100% / 0% | 48% | 50% | 153 | two-sided maker (queue edge) |
| `0x605b2f9d` | 67 | 4,839 | 0% | +1.87 | – | 83% / 17% | 37% | 43% | 190 | one-sided maker |
| `0x3dcbd952` | 68 | 4,778 | 0% | +1.26 | – | 100% / 0% | 73% | 56% | 186 | two-sided maker (queue edge) |
| `0xb543fd77` | 69 | 4,711 | 0% | +2.09 | – | 100% / 0% | 67% | 52% | 188 | two-sided maker (queue edge) |
| `0xbd050887` | 70 | 4,688 | 57% | +2.82 | +0.15 | 0% / 100% | 91% | 81% | 145 | pair builder, maker-led (queue edge) |
| `0x630f2f2f` | taker list | 4,604 | 91% | +31.84 | +8.35 | 99% / 1% | 0% | 1% | 322 | directional taker |
| `0x6d2a5dec` | 72 | 4,473 | 0% | +2.12 | -43.66 | 100% / 0% | 23% | 13% | 197 | one-sided maker |
| `0xcc39a528` | 73 | 4,453 | 0% | +3.24 | – | 0% / 100% | 17% | 19% | 214 | one-sided maker |
| `0xbfa0ed0c` | 74 | 4,431 | 0% | +1.96 | – | 0% / 100% | 75% | 78% | 191 | two-sided maker (queue edge) |
| `0xbb2068ed` | 75 | 4,369 | 49% | +1.17 | +1.10 | 100% / 0% | 50% | 49% | 163 | mixed |
| `0xbdac960a` | 76 | 4,326 | 0% | +0.90 | -6.80 | 58% / 42% | 62% | 48% | nan | two-sided maker (queue edge) |
| `0x118ddab2` | 77 | 4,263 | 0% | +1.74 | – | 84% / 16% | 36% | 42% | 191 | one-sided maker |
| `0x5e6f00ff` | 78 | 4,185 | 0% | +4.36 | – | 100% / 0% | 48% | 40% | 145 | two-sided maker (queue edge) |
| `0x097080e9` | taker list | 4,130 | 66% | +1.54 | +1.07 | 49% / 51% | 52% | 50% | 165 | pair taker (speed edge) |
| `0x920e3ccc` | 80 | 4,110 | 4% | +12.99 | -27.51 | 100% / 0% | 32% | 49% | 243 | one-sided maker |
| `0x6fcd89fc` | taker list | 4,006 | 0% | +1.50 | – | 83% / 17% | 37% | 43% | 192 | one-sided maker |
| `0x6ac3d218` | 82 | 3,916 | 0% | +6.03 | – | 0% / 100% | 17% | 19% | 119 | one-sided maker |
| `0xacdab0b2` | 83 | 3,818 | 0% | +1.44 | – | 0% / 100% | 46% | 40% | 203 | two-sided maker (queue edge) |
| `0x815c5881` | taker list | 3,776 | 100% | – | +50.11 | 100% / 0% | 9% | 1% | 63 | directional taker |
| `0x3387ac61` | 85 | 3,763 | 0% | +1.57 | – | 100% / 0% | 95% | 80% | 179 | two-sided maker (queue edge) |
| `0xb755a02e` | 86 | 3,708 | 37% | +3.94 | +0.40 | 100% / 0% | 49% | 46% | 176 | mixed |
| `0xf9b7876b` | 87 | 3,626 | 0% | +0.80 | – | 100% / 0% | 85% | 65% | 185 | two-sided maker (queue edge) |
| `0xed6dac45` | 88 | 3,577 | 0% | +1.45 | – | 83% / 17% | 37% | 43% | 191 | one-sided maker |
| `0x92d16f94` | taker list | 3,423 | 2% | +1.80 | +4.27 | 100% / 0% | 45% | 47% | 152 | two-sided maker (queue edge) |
| `0xa5e90726` | 90 | 3,385 | 13% | +0.38 | +1.31 | 100% / 0% | 0% | 0% | 41 | mixed |
| `0xcfdf4287` | 91 | 3,383 | 40% | +10.67 | +2.89 | 95% / 5% | 39% | 32% | 100 | mixed |
| `0xf3ce251f` | 92 | 3,277 | 48% | +6.77 | +3.76 | 100% / 0% | 45% | 51% | 150 | mixed |
| `0x86b9a88a` | 93 | 3,094 | 17% | +0.57 | +0.66 | 100% / 0% | 86% | 91% | 110 | pair builder, maker-led (queue edge) |
| `0xa43e8d96` | 94 | 3,093 | 62% | +2.34 | -0.19 | 0% / 100% | 98% | 88% | 165 | pair taker (speed edge) |
| `0xa716193f` | taker list | 2,981 | 100% | – | +0.94 | 95% / 5% | 10% | 10% | 191 | directional taker |
| `0xbe6b5706` | taker list | 2,888 | 3% | +1.43 | +5.53 | 100% / 0% | 45% | 48% | 158 | two-sided maker (queue edge) |
| `0x6738a462` | taker list | 2,825 | 2% | +1.75 | -5.09 | 100% / 0% | 45% | 47% | 158 | two-sided maker (queue edge) |
| `0x424eb20f` | 98 | 2,818 | 50% | +2.07 | -0.19 | 100% / 0% | 50% | 49% | 165 | mixed |
| `0xb0a3c4d6` | taker list | 2,744 | 100% | +8.11 | +1.27 | 72% / 28% | 57% | 53% | 191 | pair taker (speed edge) |
| `0xca01ebc1` | 100 | 2,683 | 24% | +5.55 | -0.24 | 100% / 0% | 21% | 30% | 191 | mixed |
| `0x33731e97` | 101 | 2,659 | 0% | +22.65 | – | 100% / 0% | 8% | 7% | 105 | one-sided maker |
| `0x0524ed6b` | 102 | 2,648 | 0% | +2.59 | – | 0% / 100% | 15% | 17% | 186 | one-sided maker |
| `0xa7d6191f` | taker list | 2,647 | 0% | +2.33 | – | 49% / 51% | 61% | 45% | 168 | two-sided maker (queue edge) |
| `0x73adf00f` | 104 | 2,640 | 0% | +1.34 | – | 100% / 0% | 91% | 76% | 168 | two-sided maker (queue edge) |
| `0x33352c02` | taker list | 2,621 | 48% | +16.81 | +6.89 | 100% / 0% | 0% | 0% | 357 | mixed |
| `0xcd31036f` | 106 | 2,615 | 0% | +30.63 | – | 100% / 0% | 8% | 15% | 283 | one-sided maker |
| `0x7246868b` | 107 | 2,608 | 0% | +3.37 | – | 0% / 100% | 14% | 17% | 147 | one-sided maker |
| `0xe80ce79c` | 108 | 2,589 | 0% | +0.96 | -2.34 | 100% / 0% | 88% | 86% | 163 | two-sided maker (queue edge) |
| `0xba62d681` | taker list | 2,521 | 83% | +30.42 | +13.72 | 100% / 0% | 45% | 39% | 164 | pair taker (speed edge) |
| `0x5916ce25` | taker list | 2,519 | 100% | – | +0.35 | 0% / 100% | 62% | 58% | 170 | pair taker (speed edge) |
| `0x64c76885` | 110 | 2,515 | 0% | +1.94 | – | 100% / 0% | 39% | 50% | 99 | one-sided maker |
| `0xeba7be14` | 111 | 2,515 | 0% | +0.23 | +484.69 | 100% / 0% | 2% | 0% | 52 | one-sided maker |
| `0x9d5f1b8e` | 112 | 2,494 | 0% | +4.47 | – | 0% / 100% | 15% | 17% | 115 | one-sided maker |
| `0x3d1e9bf2` | taker list | 2,454 | 99% | +0.11 | +2.09 | 92% / 8% | 13% | 3% | 181 | directional taker |
| `0x18ec7b0e` | 114 | 2,430 | 0% | +6.91 | – | 100% / 0% | 48% | 41% | 212 | two-sided maker (queue edge) |
| `0x503742d8` | 115 | 2,405 | 4% | +0.40 | +80.94 | 100% / 0% | 3% | 0% | 24 | one-sided maker |
| `0x6f7b59fb` | taker list | 2,393 | 100% | – | +3.38 | 100% / 0% | 0% | 0% | 34 | final-seconds taker (speed edge) |
| `0x9f81dc42` | 116 | 2,392 | 61% | +0.82 | +1.15 | 98% / 2% | 0% | 0% | 114 | directional taker |
| `0x42338f0d` | taker list | 2,363 | 2% | +1.36 | -1.05 | 100% / 0% | 46% | 48% | 154 | two-sided maker (queue edge) |
| `0x5e2b9261` | taker list | 2,319 | 100% | – | +1.30 | 74% / 26% | 42% | 51% | 112 | pair taker (speed edge) |
| `0x4681b48c` | 119 | 2,319 | 0% | +2.38 | – | 100% / 0% | 96% | 91% | nan | two-sided maker (queue edge) |
| `0xe6771c80` | 120 | 2,292 | 0% | +3.29 | – | 0% / 100% | 15% | 15% | 131 | one-sided maker |
| `0x5d4aba8a` | taker list | 2,156 | 100% | – | +1.46 | 100% / 0% | 40% | 46% | 98 | directional taker |
| `0x5d54bd31` | 122 | 2,127 | 2% | +1.24 | -0.73 | 100% / 0% | 45% | 48% | 157 | two-sided maker (queue edge) |
| `0xf8e3da93` | 123 | 2,123 | 2% | +1.18 | +0.55 | 100% / 0% | 46% | 48% | 157 | two-sided maker (queue edge) |
| `0xfc4a8f47` | 124 | 2,120 | 0% | +2.13 | – | 0% / 100% | 17% | 18% | 169 | one-sided maker |
| `0x885278f0` | 125 | 2,118 | 0% | +0.95 | – | 100% / 0% | 40% | 26% | nan | two-sided maker (queue edge) |
| `0xb3b4c5e0` | 126 | 2,022 | 21% | +0.53 | +0.25 | 98% / 2% | 0% | 0% | 58 | mixed |
| `0x079514d8` | 127 | 2,021 | 0% | +2.25 | – | 0% / 100% | 59% | 49% | 203 | two-sided maker (queue edge) |
| `0x69720b2a` | 128 | 2,017 | 0% | +0.91 | -36.73 | 100% / 0% | 90% | 87% | 167 | two-sided maker (queue edge) |
| `0x5c4600b3` | 129 | 2,009 | 0% | +3.39 | – | 90% / 10% | 34% | 35% | 150 | one-sided maker |
| `0xcf0a8259` | 130 | 1,989 | 0% | +5.11 | – | 100% / 0% | 48% | 41% | 203 | two-sided maker (queue edge) |
| `0xdc6fd6e6` | taker list | 1,981 | 100% | – | +3.70 | 100% / 0% | 36% | 38% | 158 | directional taker |
| `0x4d0f7b8e` | taker list | 1,969 | 100% | – | +7.09 | 100% / 0% | 0% | 0% | 595 | directional taker |
| `0x9de2748e` | taker list | 1,952 | 100% | – | +1.97 | 100% / 0% | 0% | 0% | 172 | directional taker |
| `0x4228048e` | taker list | 1,839 | 99% | -33.83 | +6.85 | 31% / 69% | 33% | 36% | 140 | directional taker |
| `0x5178541f` | taker list | 1,759 | 100% | -100.00 | +13.52 | 100% / 0% | 5% | 7% | 232 | directional taker |
| `0xc7681a3b` | taker list | 1,428 | 100% | – | +0.45 | 92% / 8% | 0% | 0% | 108 | directional taker |
| `0x7cb6b8ed` | taker list | 1,424 | 86% | -0.53 | +2.37 | 75% / 25% | 2% | 2% | nan | directional taker |
| `0x89133ded` | taker list | 1,339 | 100% | – | +3.80 | 100% / 0% | 0% | 0% | 49 | directional taker |
| `0x9464cffa` | taker list | 1,312 | 100% | – | +1.22 | 100% / 0% | 0% | 0% | 226 | directional taker |
| `0x937d3ca8` | taker list | 1,247 | 100% | – | +10.79 | 100% / 0% | 5% | 3% | 58 | directional taker |
| `0x22b36065` | taker list | 1,237 | 100% | – | +17.18 | 100% / 0% | 0% | 1% | 295 | directional taker |
| `0xd7c4533e` | taker list | 1,225 | 100% | – | +12.06 | 100% / 0% | 0% | 0% | nan | directional taker |

Per wallet or group, with the hypothesis and the verdict:

| # | Wallet (rank) | Profile | Hypothesis | Verdict |
|---|---|---|---|---|
| 1 | `0x7d211801` (1) | 100% taker, BTC 5m (93%), 18 markets/day, $2.5k per market in 2–6 clips, 100–290 s before the end, paid 26–94¢, held to settlement. Active 19:00–10:00 UTC. No Binance move in the 0.5–10 s before its fills; 60% of first entries are against the move since the open. Its buying moves the ask +1.5¢ within a second; 35% of its quotes are still there at +1 s. P&L +7.8¢/$, market-bootstrap 90% CI [−0.1, +19.5]; 99 of 247 markets and 2/3 of the P&L on 11-17 | Wins come from entries that agree with the move since the open (0–10 bp, paid 61–72¢, won 73–89% of 88 markets) → W1 | **W1 fails at dev** (0 of 18). The wallet's own P&L is not distinguishable from luck |
| 2 | `0x409add9d` (26) | Same hours, market, timing and clip pattern as #1 at a fifth of the size; 54% taker, the maker fills lose 11¢/$ | Same as #1 | Covered by W1 |
| 3 | `0xdfb24e97` (27) | Taker P&L +$8.9k on $45k: $41k of it bought with 0–10 s left at up to 97¢, +19¢/$. Small maker clips elsewhere, flat | Buys the decided side in the last seconds from quotes not yet pulled | **Speed edge, skip** (final-seconds race; M2 covered the final minute at our speed) |
| 4 | `0x0dbd0e1d` (3) | All 5 assets, both timeframes, 746 markets/day, 5–6 share clips, 94% buys, 42% taker. Below 10¢: +55¢/$ on $18k; 10–25¢: +28¢/$ on $47k. Negative on 4 of the last 7 days | Buy cheap sides with ≥ 120 s left → W3 | **W3 fails at dev** (0 of 24; the blind rule loses 1–3¢/share). The wallet selects which cheap sides to buy; no public feature found for it yet |
| 5 | `0x576b0696` (16) | 82% taker, BTC 15m (60%), buys both sides in 54% of markets, 58% of shares paired, +0.6¢/$ on $1.45M of taker volume | Completes pairs under $1 when the two asks allow it | **Speed edge, skip**: a two-leg taker at 0.6¢/$ gross has no room for a 1 s delay on either leg (two-legs and paired-gap families closed) |
| 6 | `0x3725d52f`, `0x32ed2e54`, `0xc2ad03f7` (2, 4, 5) | Three accounts with the same footprint: 75–78k fills, $2.3–2.4M, 98% maker, BTC 5m 77% / 15m 22%, both sides in 65% of markets, 61% paired, +1.0 to +1.9¢/$ | Two-sided maker buying both sides below $1 → W5 | **W5/W5b fail at dev**; edge is quote management: queue/speed, skip |
| 7 | `0xa7349eac`, `0x949ff46e`, `0x484e5213`, `0xe1e556d1` (7, 8, 13, 23) | 100% maker, sells only (minted pairs), both sides in 49–99% of markets, 3–90 fills per market at all levels, +0.9 to +5.0¢/$; best on the cheap levels (sold below 25¢: +7 to +35¢/$) | Same ladder seen from the sell side → W5 | Same verdict |
| 8 | `0x80eff2fa` (22), `0xc53375ff` (6) | Buy both sides in 98–99% of markets, 85–88% paired; `0xc533` adds a taker leg that loses 0.2¢/$ while its maker leg earns 2.0¢/$ | Pair builder: maker on one side, completes on the other | Same verdict; the taker leg confirms that crossing to complete a pair costs money |
| 9 | `0x4343e9a7`, `0x630f2f2f`, `0x22b36065` (taker-led list 4, 6, 24) | Takers that buy near 50¢ around the open. `0x4343`: BTC 5m, $84k of $85k bought before the window opens, +6.3¢/$. `0x630f`: BTC 15m, 1,142 buys at 50–58¢ about 25 s before the open, +13.6¢/$. `0x22b3`: 5m, $2–8 clips 4–14 s after the open, positive on 15 of 16 days, +17¢/$ on $7k | The strike is the 60 s TWAP at the start, so a move in the last minute before the open gives one side a head start → W6 | **W6: 1 of 24 dev cells cleared (BTC 15m, 10 s before the open, ≥ 2 bp: +4.52¢ [+0.25, +8.64], 364 fills); validation 12-01..05: −7.73¢ [−13.67, −1.76], 191 fills. Failed.** The book already charges for the head start (mean paid 55¢) |
| 10 | `0x2277c18f` (taker-led 5) | $2.4M bought at 99¢+ in the last 30 s, 99% of markets won, +0.2¢/$; one day of −$2.9k wipes five average days | Late favourite at 99¢ | **Closed family (late dump), skip**: 0.2¢/$ before any delay, tail risk |
| 11 | `0x815c5881` (taker-led 7) | 480-share clips at 1¢ with 30–120 s left, $5 a market; +64¢/$ on $6k below 10¢ | Lottery tickets at 1¢ | **Skip**: W3 shows asks ≤ 10¢ with 120 s left lose 1.1¢/share (won 2.5%, paid 3.5¢); about 21 wins against 13 expected is within chance for one wallet picked from thousands |
| 12 | `0xa716193f`, `0x19b38230` (taker-led 8, 3) | Favourite buyers at 90–98¢ on BTC 15m / 5m, +0.4 to +0.9¢/$ | Favourites late | **Closed family (final-minute favourites), skip** |
| 13 | `0x0ca4e9d2`, `0xd84403ef` (10, 17) | BTC 5m pair builders in 30-share clips: both sides in 82–96% of markets, 77–84% of shares paired. Maker fills +2.1 to +2.9¢/$, taker fills −0.4 to +0.8¢/$ | Buy each side when it dips, hold the pair | Same as W5b (a level at 40¢ on both sides, cancelled 60–120 s before the end: strict −2.4¢, queue-front −1.3¢): **maker edge, skip** |
| 14 | `0xba62d681`, `0x5178541f` (taker-led 10, 18) | Small takers ($13–16k in 18 days), +13 to +16¢/$, 10–38 markets a day, no fixed time or price pattern; `0xba62` made everything in 8 days and stopped | none found | **No rule**; sample too small to tell from luck |
| 15 | `0x82aad706`, `0x6630185d` (excluded by the 10-day rule; +$73.6k in 9 days and +$9.9k in 10) | 88–90% of fills are small maker clips; the money is in a few hundred taker clips of 100–2,000 shares on BTC 5m/15m, 30–300 s before the end. `0x82aad706`'s large BTC 5m taker entries: median 104 s left, median price 76¢, 68% with the Binance move since the open, no reaction to the last 0.5–10 s; 43% of its quotes still there at +1 s. 64% of its P&L came on two days; its BTC 5m taker entries alone: +6.5¢/$, market-bootstrap 90% CI [−8.2, +18.8] | Late leader continuation: 60–120 s left, move since the open > 3 bp, buy the leader at 60–97¢ → W7 | **W7 fails at dev, 0 of 12 cells** (largest cell: 120 s left, 3–10 bp, 75–90¢: −0.70¢ [−4.84, +3.12], 244 fills). A size bettor with two very good days |
| 16 | `0xe419ed7a`, `0xf70c7732` (51, 58) | Pre-open makers: 87–100% maker, buys at 49–50¢ on one side of BTC 5m, 60–150 s before the window opens, 130–390 markets a day, +6.0¢/$ on $69k and +2.8¢/$ on $241k | Before the open nothing has happened yet, so a resting bid near 50¢ might earn the half-spread without being picked off → M2 (all pre-open maker fills) | **No structural edge: M2 shows pre-open maker fills at 47–53¢ earn −0.21¢/share on 545k shares a day** (BTC 5m at 49.5–50.5¢: +0.83¢ [−0.31, +2.04]; under 49.5¢: −0.94¢). These two are above the population by selection of side or by luck; no public signal found for the side |
| 17 | Queue ranks 31–58 (28 wallets) | Classified by footprint only (table above): 14 two-sided makers, 3 pair builders, 5 one-sided makers, 5 mixed, 1 pair taker; no new directional taker | — | Same classes as the top 30: queue or speed edge; not profiled further |
| 18 | Top 14 wallets on ETH and alt markets only (same filter, not already in the queue) | P&L $2.4k–$10.5k each in 18 days. By footprint: 6 two-sided makers, 3 pair takers, 2 one-sided makers, 1 final-seconds taker, 2 mixed (`0x33352c02`: +$2.6k, maker fills +16.8¢/$ and taker fills +6.9¢/$ on one side per market) | — | No new class and no wallet large enough to tell from luck; not profiled further |
| 19 | Taker-led list ranks 10–25 (13 wallets) | P&L $1.2k–$2.5k each in 18 days, 99–100% taker. 12 directional (one of them, `0x4d0f7b8e`, buys about five minutes before the open like `0x4343e9a7`), 1 pair taker | Covered by W1, W6, W7 | At $70–140 a day each, with 191 wallets passing the same filter, these are what chance leaves; not profiled further |
| 20 | Queue ranks 59–110 (50 wallets, P&L $2.9k–$5.3k each) | Classified by footprint only: 20 two-sided makers, 18 one-sided makers, 8 mixed, 2 pair builders, 1 pair taker, 1 directional taker | — | Below rank 30 the list is makers with a few thousand dollars each; nothing new. Extraction stopped here to stay inside the 2 GB write budget |

**Rule tests so far** (fills valued at the book 1,000 ms after the signal, both books ≤ 2 s old, limit = seen ask + 1¢, ≥ 5 shares shown; bootstrap by window):

### W1: leader continuation, BTC 5m (from `0x7d211801`, `0x409add9d`): fails at dev, 0 of 18 cells
Dev 11-14..22. The one cell with a lower bound above zero has 44 fills.

| cell | signals | fills | still fillable at +1 s | ¢/share at the seen ask (all signals) | net ¢/share at +1 s | 90% CI | win | mean paid | days + | clears |
|---|---|---|---|---|---|---|---|---|---|---|
| L240 r(0,3] ask[0.45,0.60) | 332 | 239 | 72% | -3.68 | -6.71 | [-11.89, -1.46] | 46.4% | 0.516 | 33% of 9 | no |
| L240 r(0,3] ask[0.60,0.75) | 259 | 214 | 83% | -6.26 | -6.19 | [-11.71, -0.69] | 60.3% | 0.650 | 33% of 9 | no |
| L240 r(0,3] ask[0.75,0.90) | 53 | 44 | 83% | +4.72 | +2.03 | [-7.66, +10.91] | 81.8% | 0.787 | 67% of 9 | no |
| L240 r(3,10] ask[0.45,0.60) | 218 | 169 | 78% | +1.94 | +1.91 | [-4.12, +8.40] | 56.2% | 0.527 | 56% of 9 | no |
| L240 r(3,10] ask[0.60,0.75) | 495 | 374 | 76% | -0.11 | -1.94 | [-5.78, +2.04] | 66.6% | 0.671 | 22% of 9 | no |
| L240 r(3,10] ask[0.75,0.90) | 373 | 303 | 81% | +0.13 | -0.72 | [-4.39, +2.81] | 80.5% | 0.802 | 44% of 9 | no |
| L240 r(10,inf] ask[0.45,0.60) | 18 | 10 | 56% | +6.24 | +7.41 | [-19.00, +29.87] | 60.0% | 0.510 | 50% of 6 | no |
| L240 r(10,inf] ask[0.60,0.75) | 117 | 76 | 65% | +0.49 | -1.70 | [-11.32, +7.07] | 67.1% | 0.673 | 33% of 9 | no |
| L240 r(10,inf] ask[0.75,0.90) | 252 | 214 | 85% | +0.17 | +0.46 | [-3.85, +4.66] | 83.6% | 0.823 | 44% of 9 | no |
| L180 r(0,3] ask[0.45,0.60) | 189 | 142 | 75% | -6.52 | -4.91 | [-11.39, +1.92] | 47.2% | 0.505 | 44% of 9 | no |
| L180 r(0,3] ask[0.60,0.75) | 188 | 143 | 76% | -1.32 | -1.04 | [-7.56, +5.30] | 65.7% | 0.653 | 44% of 9 | no |
| L180 r(0,3] ask[0.75,0.90) | 82 | 62 | 76% | +7.08 | +6.89 | [-0.14, +13.19] | 87.1% | 0.791 | 89% of 9 | no |
| L180 r(3,10] ask[0.45,0.60) | 129 | 98 | 76% | -5.52 | -3.37 | [-11.64, +4.70] | 51.0% | 0.528 | 33% of 9 | no |
| L180 r(3,10] ask[0.60,0.75) | 310 | 214 | 69% | -1.67 | -3.19 | [-8.50, +1.97] | 65.0% | 0.667 | 33% of 9 | no |
| L180 r(3,10] ask[0.75,0.90) | 428 | 335 | 78% | -0.71 | -0.21 | [-3.83, +3.14] | 82.1% | 0.813 | 44% of 9 | no |
| L180 r(10,inf] ask[0.45,0.60) | 14 | 8 | 57% | +1.28 | -3.54 | [-29.24, +22.02] | 50.0% | 0.519 | 40% of 5 | no |
| L180 r(10,inf] ask[0.60,0.75) | 75 | 44 | 59% | +4.05 | +10.08 | [+0.65, +19.68] | 79.5% | 0.680 | 62% of 8 | no |
| L180 r(10,inf] ask[0.75,0.90) | 233 | 178 | 76% | +0.97 | +0.40 | [-3.92, +4.44] | 84.8% | 0.835 | 67% of 9 | no |

### W3: buy the cheap side, all assets (from `0x0dbd0e1d`): fails at dev, 0 of 24 cells
Dev 11-14..29. The cheap side is overpriced by 1–3¢ at every time and on every asset group; 83–93% of the quotes are still there after a second, because nobody wants them.

| cell | signals | fills | still fillable at +1 s | ¢/share at the seen ask (all signals) | net ¢/share at +1 s | 90% CI | win | mean paid | days + | clears |
|---|---|---|---|---|---|---|---|---|---|---|
| 5m L240 ask(0.00,0.10] btc+eth | 450 | 399 | 89% | -2.67 | -2.58 | [-4.17, -0.88] | 4.3% | 0.065 | 12% of 16 | no |
| 5m L240 ask(0.00,0.10] alts | 642 | 534 | 83% | -2.35 | -1.93 | [-3.41, -0.37] | 4.9% | 0.066 | 25% of 16 | no |
| 5m L240 ask(0.10,0.25] btc+eth | 2379 | 1970 | 83% | -2.67 | -3.03 | [-4.36, -1.62] | 15.6% | 0.179 | 19% of 16 | no |
| 5m L240 ask(0.10,0.25] alts | 3550 | 2775 | 78% | -2.06 | -1.96 | [-3.13, -0.78] | 16.3% | 0.177 | 31% of 16 | no |
| 5m L180 ask(0.00,0.10] btc+eth | 1920 | 1754 | 91% | -1.11 | -0.68 | [-1.49, +0.12] | 4.6% | 0.050 | 50% of 16 | no |
| 5m L180 ask(0.00,0.10] alts | 2680 | 2273 | 85% | -1.36 | -1.63 | [-2.33, -0.94] | 3.9% | 0.054 | 25% of 16 | no |
| 5m L180 ask(0.10,0.25] btc+eth | 2828 | 2286 | 81% | -1.39 | -1.25 | [-2.55, +0.00] | 16.0% | 0.166 | 50% of 16 | no |
| 5m L180 ask(0.10,0.25] alts | 4348 | 3260 | 75% | -2.24 | -2.14 | [-3.15, -1.14] | 14.6% | 0.163 | 31% of 16 | no |
| 5m L120 ask(0.00,0.10] btc+eth | 3772 | 3508 | 93% | -1.15 | -1.13 | [-1.51, -0.68] | 2.5% | 0.035 | 19% of 16 | no |
| 5m L120 ask(0.00,0.10] alts | 5247 | 4612 | 88% | -1.62 | -1.50 | [-1.88, -1.13] | 2.6% | 0.039 | 6% of 16 | no |
| 5m L120 ask(0.10,0.25] btc+eth | 2289 | 1776 | 78% | -2.18 | -2.11 | [-3.48, -0.77] | 14.4% | 0.158 | 19% of 16 | no |
| 5m L120 ask(0.10,0.25] alts | 3442 | 2582 | 75% | -2.41 | -2.09 | [-3.13, -1.02] | 13.9% | 0.156 | 19% of 16 | no |
| 15m L720 ask(0.00,0.10] btc+eth | 67 | 67 | 100% | +1.04 | +1.16 | [-4.35, +6.92] | 9.0% | 0.075 | 33% of 15 | no |
| 15m L720 ask(0.00,0.10] alts | 110 | 99 | 90% | +0.53 | +0.50 | [-3.68, +5.25] | 8.1% | 0.073 | 33% of 15 | no |
| 15m L720 ask(0.10,0.25] btc+eth | 668 | 595 | 89% | -0.70 | -1.59 | [-4.07, +1.00] | 17.6% | 0.185 | 44% of 16 | no |
| 15m L720 ask(0.10,0.25] alts | 1059 | 898 | 85% | -0.03 | -1.23 | [-3.28, +0.98] | 18.0% | 0.187 | 50% of 16 | no |
| 15m L480 ask(0.00,0.10] btc+eth | 541 | 521 | 96% | -0.78 | -1.05 | [-2.55, +0.51] | 4.8% | 0.056 | 38% of 16 | no |
| 15m L480 ask(0.00,0.10] alts | 802 | 734 | 92% | -1.23 | -0.96 | [-2.28, +0.39] | 5.0% | 0.058 | 31% of 16 | no |
| 15m L480 ask(0.10,0.25] btc+eth | 946 | 810 | 86% | -2.72 | -2.86 | [-4.87, -0.77] | 15.6% | 0.177 | 25% of 16 | no |
| 15m L480 ask(0.10,0.25] alts | 1419 | 1161 | 82% | -1.63 | -2.12 | [-3.90, -0.45] | 15.3% | 0.170 | 25% of 16 | no |
| 15m L240 ask(0.00,0.10] btc+eth | 1252 | 1153 | 92% | -0.65 | -0.52 | [-1.33, +0.34] | 3.3% | 0.036 | 50% of 16 | no |
| 15m L240 ask(0.00,0.10] alts | 1850 | 1696 | 92% | -0.87 | -0.88 | [-1.53, -0.19] | 3.1% | 0.038 | 31% of 16 | no |
| 15m L240 ask(0.10,0.25] btc+eth | 747 | 610 | 82% | -1.85 | -1.91 | [-4.15, +0.55] | 15.1% | 0.164 | 31% of 16 | no |
| 15m L240 ask(0.10,0.25] alts | 1068 | 802 | 75% | -2.05 | -2.40 | [-4.40, -0.30] | 14.5% | 0.164 | 38% of 16 | no |

### W5 / W5b: static two-sided ladder (from the maker group): fails at dev, 0 of 48 cells
Strict fills (a print strictly through the level) and the queue-front upper bound (a print at the level) are both negative, with or without cancelling before the end. BTC 5m trades beyond 20¢ / 80¢ with more than 120 s left in 92% of windows, so a resting level is almost always reached, and it is reached when it is wrong. The makers' edge is therefore in when they cancel and re-quote, not in where they rest: a speed and queue edge.

| cell | windows | strict fills | pairs completed (strict) | strict net ¢/share | 90% CI | days + | touch fills | touch net ¢/share | clears (before markout) |
|---|---|---|---|---|---|---|---|---|---|
| 5m btc B=0.10 | 4388 | 4730 | 361 | -2.37 | [-2.93, -1.78] | 12% | 4794 | -1.13 | no |
| 5m btc B=0.20 | 4388 | 5315 | 945 | -2.22 | [-2.94, -1.52] | 12% | 5379 | -1.24 | no |
| 5m btc B=0.30 | 4388 | 6031 | 1660 | -2.46 | [-3.11, -1.82] | 6% | 6135 | -1.23 | no |
| 5m btc B=0.40 | 4388 | 6981 | 2606 | -2.64 | [-3.13, -2.18] | 0% | 7109 | -1.53 | no |
| 5m eth B=0.10 | 4385 | 4700 | 335 | -2.87 | [-3.45, -2.30] | 6% | 4745 | -1.99 | no |
| 5m eth B=0.20 | 4385 | 5247 | 881 | -3.19 | [-3.87, -2.49] | 6% | 5331 | -1.88 | no |
| 5m eth B=0.30 | 4385 | 5945 | 1577 | -3.44 | [-4.14, -2.81] | 6% | 6042 | -2.26 | no |
| 5m eth B=0.40 | 4385 | 6839 | 2468 | -3.85 | [-4.34, -3.34] | 6% | 6944 | -2.92 | no |
| 5m alts B=0.10 | 13130 | 13708 | 821 | -3.79 | [-4.10, -3.48] | 0% | 13853 | -2.97 | no |
| 5m alts B=0.20 | 13130 | 15244 | 2212 | -5.32 | [-5.73, -4.92] | 0% | 15400 | -4.48 | no |
| 5m alts B=0.30 | 13130 | 17087 | 4013 | -6.37 | [-6.75, -6.00] | 0% | 17285 | -5.50 | no |
| 5m alts B=0.40 | 13130 | 19388 | 6292 | -7.46 | [-7.79, -7.13] | 0% | 19710 | -6.37 | no |
| 15m btc B=0.10 | 1475 | 1596 | 139 | -1.29 | [-2.30, -0.17] | 44% | 1612 | -0.38 | no |
| 15m btc B=0.20 | 1475 | 1785 | 328 | -1.62 | [-2.82, -0.45] | 31% | 1818 | -0.14 | no |
| 15m btc B=0.30 | 1475 | 2034 | 576 | -1.63 | [-2.73, -0.60] | 19% | 2065 | -0.56 | no |
| 15m btc B=0.40 | 1475 | 2357 | 898 | -1.82 | [-2.63, -1.01] | 6% | 2393 | -0.89 | no |
| 15m eth B=0.10 | 1473 | 1587 | 131 | -1.75 | [-2.79, -0.71] | 44% | 1607 | -0.60 | no |
| 15m eth B=0.20 | 1473 | 1775 | 318 | -2.03 | [-3.21, -0.87] | 19% | 1803 | -0.75 | no |
| 15m eth B=0.30 | 1473 | 2026 | 569 | -1.87 | [-2.98, -0.80] | 25% | 2067 | -0.44 | no |
| 15m eth B=0.40 | 1473 | 2343 | 886 | -2.14 | [-2.94, -1.35] | 12% | 2377 | -1.25 | no |
| 15m alts B=0.10 | 4392 | 4516 | 277 | -3.53 | [-4.10, -2.97] | 0% | 4589 | -2.48 | no |
| 15m alts B=0.20 | 4392 | 5081 | 745 | -4.83 | [-5.53, -4.13] | 0% | 5164 | -3.58 | no |
| 15m alts B=0.30 | 4392 | 5855 | 1488 | -4.23 | [-4.88, -3.56] | 12% | 5933 | -3.27 | no |
| 15m alts B=0.40 | 4392 | 6633 | 2265 | -5.75 | [-6.31, -5.23] | 0% | 6719 | -4.95 | no |

| cell | windows | strict fills | pairs completed (strict) | strict net ¢/share | 90% CI | days + | touch fills | touch net ¢/share | clears (before markout) |
|---|---|---|---|---|---|---|---|---|---|
| 5m btc B=0.20 C=120 | 4381 | 3988 | 151 | -1.82 | [-2.84, -0.90] | 25% | 4128 | -0.89 | no |
| 5m btc B=0.30 C=120 | 4381 | 5244 | 907 | -1.83 | [-2.67, -1.02] | 19% | 5403 | -0.65 | no |
| 5m btc B=0.40 C=120 | 4381 | 6572 | 2204 | -2.40 | [-3.00, -1.84] | 12% | 6749 | -1.27 | no |
| 5m btc B=0.20 C=60 | 4385 | 4894 | 573 | -2.04 | [-2.83, -1.27] | 19% | 4984 | -1.00 | no |
| 5m btc B=0.30 C=60 | 4385 | 5804 | 1436 | -2.21 | [-2.90, -1.52] | 6% | 5918 | -0.97 | no |
| 5m btc B=0.40 C=60 | 4385 | 6871 | 2499 | -2.57 | [-3.08, -2.08] | 0% | 7014 | -1.46 | no |
| 5m eth B=0.20 C=120 | 4381 | 3839 | 126 | -3.33 | [-4.27, -2.38] | 12% | 3986 | -1.99 | no |
| 5m eth B=0.30 C=120 | 4381 | 5101 | 788 | -3.57 | [-4.35, -2.77] | 12% | 5241 | -2.30 | no |
| 5m eth B=0.40 C=120 | 4381 | 6398 | 2031 | -3.80 | [-4.39, -3.22] | 6% | 6544 | -2.85 | no |
| 5m eth B=0.20 C=60 | 4385 | 4786 | 503 | -2.97 | [-3.72, -2.17] | 12% | 4897 | -1.74 | no |
| 5m eth B=0.30 C=60 | 4385 | 5695 | 1329 | -3.31 | [-3.99, -2.60] | 6% | 5803 | -2.08 | no |
| 5m eth B=0.40 C=60 | 4385 | 6724 | 2353 | -3.86 | [-4.38, -3.34] | 6% | 6840 | -2.91 | no |
| 15m btc B=0.20 C=120 | 1474 | 1571 | 163 | -1.92 | [-3.37, -0.56] | 25% | 1631 | -0.50 | no |
| 15m btc B=0.30 C=120 | 1474 | 1922 | 465 | -1.80 | [-3.03, -0.55] | 25% | 1962 | -0.69 | no |
| 15m btc B=0.40 C=120 | 1474 | 2309 | 851 | -1.84 | [-2.70, -1.04] | 6% | 2351 | -0.91 | no |
| 15m btc B=0.20 C=60 | 1474 | 1705 | 258 | -1.52 | [-2.81, -0.33] | 31% | 1750 | +0.00 | no |
| 15m btc B=0.30 C=60 | 1474 | 1997 | 540 | -1.56 | [-2.68, -0.42] | 25% | 2029 | -0.48 | no |
| 15m btc B=0.40 C=60 | 1474 | 2345 | 887 | -1.66 | [-2.49, -0.85] | 6% | 2381 | -0.73 | no |
| 15m eth B=0.20 C=120 | 1473 | 1588 | 175 | -2.18 | [-3.62, -0.82] | 31% | 1624 | -0.85 | no |
| 15m eth B=0.30 C=120 | 1473 | 1927 | 472 | -1.82 | [-3.07, -0.63] | 31% | 1974 | -0.47 | no |
| 15m eth B=0.40 C=120 | 1473 | 2294 | 837 | -2.21 | [-3.11, -1.34] | 25% | 2333 | -1.34 | no |
| 15m eth B=0.20 C=60 | 1473 | 1705 | 252 | -2.05 | [-3.29, -0.79] | 25% | 1739 | -0.74 | no |
| 15m eth B=0.30 C=60 | 1473 | 1994 | 537 | -1.77 | [-2.86, -0.64] | 38% | 2038 | -0.41 | no |
| 15m eth B=0.40 C=60 | 1473 | 2330 | 873 | -2.10 | [-2.95, -1.32] | 25% | 2365 | -1.23 | no |

### W6: head start against the TWAP strike at the open (from `0x4343e9a7`, `0x630f2f2f`, `0x22b36065`): passes dev in one cell, fails validation
Taker-led list: the same filter with taker share ≥ 80% gives 191 wallets; their P&L is small ($1–6k after the first two), which is what selection from 36,684 wallets produces by chance.

| cell | signals | fills | still fillable at +1 s | ¢/share at the seen ask (all signals) | net ¢/share at +1 s | 90% CI | win | mean paid | days + | clears |
|---|---|---|---|---|---|---|---|---|---|---|
| btc 5m d=-10s theta=1bp | 1171 | 950 | 81% | -1.09 | -0.66 | [-3.28, +1.82] | 56.0% | 0.551 | 44% of 9 | no |
| btc 5m d=-10s theta=2bp | 557 | 441 | 79% | -1.66 | -1.07 | [-4.74, +2.89] | 56.5% | 0.559 | 56% of 9 | no |
| btc 5m d=-10s theta=4bp | 146 | 105 | 72% | -2.73 | -5.22 | [-13.18, +3.04] | 52.4% | 0.560 | 44% of 9 | no |
| btc 5m d=+5s theta=1bp | 906 | 685 | 76% | +0.31 | -1.77 | [-4.84, +1.23] | 55.8% | 0.559 | 33% of 9 | no |
| btc 5m d=+5s theta=2bp | 492 | 352 | 72% | +1.29 | -1.61 | [-5.83, +2.88] | 56.8% | 0.568 | 44% of 9 | no |
| btc 5m d=+5s theta=4bp | 118 | 72 | 61% | +5.28 | +3.24 | [-5.50, +12.83] | 62.5% | 0.577 | 67% of 9 | no |
| btc 15m d=-10s theta=1bp | 770 | 655 | 85% | +1.57 | +1.94 | [-1.34, +5.04] | 57.6% | 0.541 | 69% of 16 | no |
| btc 15m d=-10s theta=2bp | 433 | 364 | 84% | +3.54 | +4.52 | [+0.25, +8.64] | 61.0% | 0.550 | 69% of 16 | YES |
| btc 15m d=-10s theta=4bp | 124 | 102 | 82% | +3.89 | +2.45 | [-5.53, +10.48] | 59.8% | 0.559 | 53% of 15 | no |
| btc 15m d=+5s theta=1bp | 906 | 771 | 85% | -0.34 | -1.75 | [-4.83, +1.39] | 54.9% | 0.552 | 31% of 16 | no |
| btc 15m d=+5s theta=2bp | 621 | 517 | 83% | -1.43 | -3.44 | [-7.02, +0.02] | 54.2% | 0.561 | 31% of 16 | no |
| btc 15m d=+5s theta=4bp | 238 | 189 | 79% | +1.98 | -1.10 | [-7.12, +4.85] | 57.7% | 0.573 | 44% of 16 | no |
| eth 5m+15m d=-10s theta=1bp | 2511 | 2009 | 80% | -2.10 | -2.16 | [-3.91, -0.38] | 53.9% | 0.550 | 38% of 16 | no |
| eth 5m+15m d=-10s theta=2bp | 1331 | 1065 | 80% | -2.35 | -2.21 | [-4.71, +0.24] | 54.5% | 0.557 | 56% of 16 | no |
| eth 5m+15m d=-10s theta=4bp | 380 | 298 | 78% | -0.63 | -0.09 | [-4.87, +4.41] | 57.0% | 0.561 | 56% of 16 | no |
| eth 5m+15m d=+5s theta=1bp | 2502 | 1882 | 75% | -1.23 | -2.02 | [-3.92, -0.15] | 53.9% | 0.550 | 25% of 16 | no |
| eth 5m+15m d=+5s theta=2bp | 1579 | 1184 | 75% | -0.81 | -1.44 | [-3.83, +0.97] | 55.2% | 0.557 | 44% of 16 | no |
| eth 5m+15m d=+5s theta=4bp | 563 | 414 | 74% | -1.95 | -4.03 | [-7.84, +0.15] | 53.4% | 0.564 | 31% of 16 | no |
| alts 5m+15m d=-10s theta=1bp | 6405 | 4936 | 77% | -2.43 | -2.42 | [-3.56, -1.27] | 54.2% | 0.556 | 19% of 16 | no |
| alts 5m+15m d=-10s theta=2bp | 3590 | 2730 | 76% | -1.77 | -2.00 | [-3.58, -0.47] | 55.5% | 0.564 | 38% of 16 | no |
| alts 5m+15m d=-10s theta=4bp | 989 | 735 | 74% | -1.91 | -1.17 | [-4.07, +1.67] | 57.0% | 0.570 | 56% of 16 | no |
| alts 5m+15m d=+5s theta=1bp | 6539 | 5045 | 77% | -2.97 | -3.56 | [-4.69, -2.40] | 52.5% | 0.551 | 6% of 16 | no |
| alts 5m+15m d=+5s theta=2bp | 4286 | 3289 | 77% | -3.31 | -4.11 | [-5.52, -2.64] | 52.8% | 0.559 | 12% of 16 | no |
| alts 5m+15m d=+5s theta=4bp | 1589 | 1211 | 76% | -3.99 | -5.25 | [-7.65, -2.91] | 52.4% | 0.566 | 31% of 16 | no |

Validation, read once for the cell with the highest dev lower bound:

| cell | signals | fills | still fillable at +1 s | ¢/share at the seen ask (all signals) | net ¢/share at +1 s | 90% CI | win | mean paid | days + | clears |
|---|---|---|---|---|---|---|---|---|---|---|
| btc 15m d=-10s theta=2bp | 207 | 191 | 92% | -6.76 | -7.73 | [-13.67, -1.76] | 46.6% | 0.531 | 20% of 5 | no |

### Public leaderboard (Data API v2): not usable for ranking, and why
`/v2/leaderboard?category=crypto&time_period=month&sort_by=PNL` was fetched (top 200), and the trades of its top 40 wallets with ≥ $50k volume for 11-14..12-07 (`/v2/trades?user=…&taker_only=false`, up to 15,000 rows each).
- **About 18 of the top 44 are one fleet of sell-only accounts on BTC 5m** (0% buys, 8–13k fills each, $110–190k sold each, active every day). The leaderboard credits each with a profit about equal to what it sold ($110–197k), because selling minted pairs shows up as proceeds with no cost. In the local census the same wallets made −$3.8k to +$4.5k each over 11-14..12-01, +0.9¢/$ on $2.2M together. They are the two-sided maker type of the table above.
- **The other leaders trade touch markets** ("what price will Bitcoin hit"), 50–100% of their dollars, plus the daily above-K markets (7–34%). Few trade 5m/15m at all. That is the same place DV1 points to: slower markets priced off the options surface.
- **Excluded by the brief's filter but large in the census:** `0x82aad706` made +$73.6k (+27¢/$, 90% maker, 3,763 fills) in 9 days, 11-14..11-23, then stopped; 8 of 9 days positive. It fails only the 10-day rule. Looked at next.

| LB rank (month, crypto) | wallet | name | LB P&L $ (equity change) | trades 11-14..12-07 | $ traded | active days | buys | where the $ went |
|---|---|---|---|---|---|---|---|---|
| 1 | `0xa1637e68` | cornboy | 870,993 | 8,413 | 1,588,304 | 3 | 100% | touch (hit price) 72%, daily above-K 22%, daily range 4% |
| 2 | `0x76eca410` | hqb.prediction | 717,148 | 1,106 | 189,190 | 16 | 72% | touch (hit price) 100% |
| 3 | `0xa19cbaba` | Tokor | 709,797 | 8,796 | 2,550,478 | 24 | 100% | touch (hit price) 80%, daily above-K 8%, non-crypto / unknown 6% |
| 4 | `0xf705fa04` | 0xf705fa045201391d | 692,252 | 5,488 | 4,290,763 | 24 | 69% | touch (hit price) 84%, daily above-K 15%, other crypto 0% |
| 5 | `0x93fb8127` | LlamaLoco0000 | 626,369 | 563 | 587,375 | 23 | 67% | touch (hit price) 62%, non-crypto / unknown 38% |
| 7 | `0xd1049158` | soft4never | 356,246 | 1,730 | 2,542,485 | 24 | 80% | non-crypto / unknown 52%, touch (hit price) 48% |
| 9 | `0xb392b023` | Berkaja | 297,725 | 644 | 166,785 | 19 | 59% | touch (hit price) 100% |
| 10 | `0x12bb1f6b` | 9969639 | 271,464 | 4,759 | 4,876,627 | 8 | 100% | non-crypto / unknown 56%, daily range 20%, touch (hit price) 18% |
| 11 | `0x861f4149` | D7422D98eA0d5b6Dd9 | 268,487 | 34 | 37,452 | 1 | 0% | touch (hit price) 100% |
| 12 | `0x751a2b86` | Sharky6999 | 216,639 | 5,369 | 3,342,036 | 24 | 76% | touch (hit price) 51%, non-crypto / unknown 36%, daily above-K 7% |
| 13 | `0x027e587a` | AndreasSchm | 216,119 | 187 | 12,430 | 18 | 93% | touch (hit price) 91%, non-crypto / unknown 9% |
| 15 | `0x976dcfd8` | 0x8edb6bc0E3bD8455 | 197,039 | 12,891 | 187,126 | 24 | 0% | updown 5m 100% |
| 16 | `0x4f1d5ae2` | e46m3 | 187,506 | 5,229 | 190,293 | 17 | 99% | non-crypto / unknown 71%, daily above-K 10%, other crypto 9% |
| 17 | `0xcc39a528` | 0x9E6963176a6C1f57 | 186,845 | 12,241 | 178,172 | 24 | 0% | updown 5m 100% |
| 18 | `0xcc500cbc` | justdance | 185,784 | 6,005 | 2,832,904 | 24 | 100% | touch (hit price) 100%, updown 4h 0%, other crypto 0% |
| 19 | `0xe802a40f` | 0xBCc817Fa03D1C1dD | 179,863 | 11,485 | 170,791 | 24 | 0% | updown 5m 100% |
| 20 | `0x06dc5182` | 0x06dc51826bc524d9 | 178,397 | 15,000+ | 1,793,783 | 3 | 100% | touch (hit price) 59%, daily above-K 32%, daily range 7% |
| 21 | `0x5bf67858` | 0xF2D5B971B315cDf4 | 173,001 | 11,435 | 165,784 | 24 | 0% | updown 5m 100% |
| 22 | `0xda4ef96f` | 0xB01126aFfC719160 | 169,185 | 11,002 | 157,187 | 24 | 0% | updown 5m 100% |
| 23 | `0x217d1e58` | 0xa07576c5a1f8EDf6 | 168,643 | 11,246 | 160,024 | 24 | 0% | updown 5m 100% |
| 24 | `0x2c335066` | 0x2c335066FE58fe92 | 161,068 | 15,000+ | 45,788,357 | 12 | 100% | non-crypto / unknown 99%, touch (hit price) 1%, other crypto 0% |
| 25 | `0x3798bde4` | 0x72d15794cef9DD31 | 156,160 | 10,628 | 148,187 | 24 | 0% | updown 5m 100% |
| 26 | `0xab155a20` | Eager47259 | 151,855 | 15,000+ | 964,354 | 5 | 58% | touch (hit price) 65%, daily above-K 34%, daily range 1% |
| 27 | `0xeee92f1c` | ComTruise | 150,918 | 15,000+ | 873,265 | 3 | 73% | touch (hit price) 82%, daily above-K 18% |
| 28 | `0x61d77b3c` | 0x7328630eCf36cD83 | 149,323 | 10,780 | 142,857 | 24 | 0% | updown 5m 100% |
| 29 | `0x797ad239` | 0xA0657D2B591E35eE | 147,974 | 10,453 | 139,136 | 24 | 0% | updown 5m 100% |
| 30 | `0x1f4ce554` | 0x20e5e881c81fE923 | 147,324 | 10,343 | 137,852 | 24 | 0% | updown 5m 100% |
| 31 | `0xeebde7a0` | Bonereaper | 144,736 | 15,000+ | 570,771 | 1 | 100% | updown 5m 100%, updown 15m 0% |
| 32 | `0x4a742a58` | 0x711466DcB84970B4 | 140,965 | 10,764 | 135,727 | 24 | 0% | updown 5m 100% |
| 33 | `0x252d7bae` | getbipped | 135,005 | 1,888 | 1,059,029 | 24 | 100% | touch (hit price) 100%, daily above-K 0%, updown 1d 0% |
| 34 | `0x0524ed6b` | 0x0dD4F75eA2A3bc3B | 134,779 | 10,179 | 130,839 | 24 | 0% | updown 5m 100% |
| 35 | `0xfc4a8f47` | 0x6Ccbd48BC12227b9 | 132,420 | 9,691 | 124,897 | 24 | 0% | updown 5m 100% |
| 36 | `0xb8c5238d` | 0xE528676bc13DbB68 | 131,571 | 9,506 | 123,041 | 24 | 0% | updown 5m 100% |
| 38 | `0x2dda38b6` | 0x091E5Bb3B1e8239d | 123,183 | 8,901 | 119,424 | 24 | 0% | updown 5m 100% |
| 39 | `0x82aad706` | 0x82aad706e75a6cd9 | 116,600 | 4,520 | 331,322 | 9 | 100% | updown 5m 65%, updown 15m 35%, non-crypto / unknown 1% |
| 40 | `0x30a8e805` | 0xC84e712F3C47A753 | 115,311 | 8,685 | 114,058 | 24 | 0% | updown 5m 100% |
| 41 | `0x9bbf8abf` | HandsomeLi | 114,183 | 4,518 | 1,165,483 | 24 | 27% | touch (hit price) 100% |
| 42 | `0xea6b553a` | 0x7Ca02326c99bdf7D | 113,893 | 8,930 | 111,149 | 24 | 0% | updown 5m 100% |
| 43 | `0x587050c6` | 0xf7098e5bF060edE0 | 110,773 | 8,373 | 108,258 | 24 | 0% | updown 5m 100% |
| 44 | `0x5188fa0e` | AllByMyseIf | 110,202 | 3,992 | 1,090,362 | 24 | 58% | non-crypto / unknown 79%, other crypto 10%, daily above-K 7% |

### W7: late leader continuation, BTC 5m (from `0x82aad706`, `0x6630185d`): fails at dev, 0 of 12 cells
| cell | signals | fills | still fillable at +1 s | ¢/share at the seen ask (all signals) | net ¢/share at +1 s | 90% CI | win | mean paid | days + | clears |
|---|---|---|---|---|---|---|---|---|---|---|
| L120 r(3,10] ask[0.60,0.75) | 148 | 97 | 66% | -9.24 | -6.99 | [-14.93, +1.09] | 60.8% | 0.664 | 33% of 9 | no |
| L120 r(3,10] ask[0.75,0.90) | 339 | 244 | 72% | +1.57 | -0.70 | [-4.84, +3.12] | 82.4% | 0.822 | 44% of 9 | no |
| L120 r(3,10] ask[0.90,0.97) | 252 | 209 | 83% | -0.65 | +0.39 | [-2.54, +3.17] | 93.3% | 0.925 | 56% of 9 | no |
| L120 r(10,inf] ask[0.60,0.75) | 30 | 20 | 67% | -20.72 | -14.54 | [-33.01, +4.76] | 55.0% | 0.681 | 29% of 7 | no |
| L120 r(10,inf] ask[0.75,0.90) | 114 | 76 | 67% | -3.85 | -3.98 | [-11.81, +2.74] | 80.3% | 0.833 | 25% of 8 | no |
| L120 r(10,inf] ask[0.90,0.97) | 220 | 171 | 78% | +0.39 | +1.18 | [-1.68, +3.80] | 95.3% | 0.938 | 44% of 9 | no |
| L60 r(3,10] ask[0.60,0.75) | 49 | 24 | 49% | -8.10 | -6.55 | [-23.59, +9.96] | 58.3% | 0.634 | 44% of 9 | no |
| L60 r(3,10] ask[0.75,0.90) | 118 | 67 | 57% | -4.88 | -8.02 | [-16.66, +1.05] | 73.1% | 0.801 | 11% of 9 | no |
| L60 r(3,10] ask[0.90,0.97) | 139 | 82 | 59% | -2.76 | -5.51 | [-11.39, -0.33] | 87.8% | 0.929 | 44% of 9 | no |
| L60 r(10,inf] ask[0.60,0.75) | 4 | 2 | – | – | – | – | – | – | – | no |
| L60 r(10,inf] ask[0.75,0.90) | 21 | 13 | 62% | +5.67 | +9.55 | [-4.34, +17.71] | 92.3% | 0.818 | 80% of 5 | no |
| L60 r(10,inf] ask[0.90,0.97) | 38 | 27 | 71% | -1.83 | -4.59 | [-15.94, +3.44] | 88.9% | 0.931 | 75% of 8 | no |

### M1 (descriptive): what the makers' fills are worth a second later
Every maker fill on BTC 5m on two days (11-19 and 11-26; 1.24M fills with ≥ 35 s left and a price of 5–95¢), turned into "bought a token at q", and marked to the book mid 1 s, 5 s and 30 s after the print, share-weighted. No rule, no selection of days by result.

2026-11-26 724852
| maker group | fills | shares | markout +1 s (¢/share) | +5 s | +30 s | to settlement | share with ≥ 30 s left |
|---|---|---|---|---|---|---|---|
| all other makers | 1,130,181 | 15,272,397 | +0.13 | +0.00 | +0.20 | +0.26 | 98% |
| pair builders (0xc533, 0x0ca4, 0xd844) | 39,645 | 495,235 | +1.02 | +1.04 | +1.43 | +1.85 | 98% |
| pair-buy makers (0x3725, 0x32ed, 0xc2ad) | 15,324 | 754,728 | +0.35 | +0.35 | -0.33 | +0.35 | 97% |
| sell-side makers (0xa734, 0x949f, 0x484e) | 58,789 | 706,059 | +0.04 | -0.08 | +0.18 | +0.70 | 99% |

- **The average maker is not picked off:** +0.13¢/share after one second, +0.26¢ at settlement, before rebates. A maker buys about half a cent under the mid, and about 0.4¢ of that is gone a second later.
- **The pair builders keep a full cent** (+1.0¢ at 1 s, +1.9¢ at settlement); the other two groups are at the average and earn their money at settlement on the cheap levels.
- **Our own resting orders lost 1.1–1.4¢ in the first second** (ledger §2.2, live `f7i` / `bid` arms). So we were about 1.3¢ worse than the average maker and 2.3¢ worse than the best ones on the same book. That gap is queue position and cancel timing, which is exactly what a faster engine changes: it is the number to re-measure after 12-14 (re-test list rows 9 and 10) before any maker replay is believed.

### What the leaderboard's touch traders did on the daily touch markets
Daily touch markets only (slug `will-<coin>-reach|dip-to-<K>-on-<date>`), 11-14..12-07, from the cached leaderboard wallets:

| wallet (LB rank) | fills | $ | long touch (buys Yes / sells No), share of $ | of the long $: dip | median price paid for Yes | median hours before the end | $ in the first 8 h of the day |
|---|---|---|---|---|---|---|---|
| `0xa1637e68` cornboy (1) | 4,028 | 783,527 | 16% | 72% | 0.38 | 16.7 | 68% |
| `0x751a2b86` Sharky6999 (12) | 1,518 | 524,121 | 26% | 50% | nan | 10.7 | 32% |
| `0x06dc5182` 0x06dc51826bc5 (20) | 3,260 | 507,607 | 32% | 80% | 0.32 | 13.0 | 42% |
| `0xab155a20` Eager47259 (26) | 4,059 | 387,393 | 41% | 44% | 0.07 | 14.4 | 48% |
| `0xeee92f1c` ComTruise (27) | 5,093 | 348,540 | 41% | 59% | 0.17 | 15.2 | 37% |
| `0xa19cbaba` Tokor (3) | 1,045 | 164,092 | 19% | 69% | 0.27 | 16.4 | 52% |
| `0xcc500cbc` justdance (18) | 341 | 96,378 | 9% | 99% | 0.34 | 16.2 | 40% |
| `0x252d7bae` getbipped (33) | 163 | 27,859 | 13% | 80% | 0.43 | 14.7 | 38% |

All 10 wallets with daily-touch fills: $2,846,845; long touch 27% of $; dip share of all $ 57%.

Settled P&L of those fills on BTC/ETH daily touch markets (before the 1% fee; wallets marked + had more fills than the 15,000 fetched):

| wallet (LB rank) | $ traded | P&L $ | ¢/$ | long-touch $ / P&L | short-touch $ / P&L |
|---|---|---|---|---|---|
| cornboy (1) | 782,863 | +11,767 | +1.5 | 127,978 / -35,534 | 654,885 / +47,301 |
| Sharky6999 (12) | 517,834 | +14,331 | +2.8 | 137,064 / -5,951 | 380,770 / +20,281 |
| 0x06dc51826bc5+ (20) | 500,297 | -53,427 | -10.7 | 162,134 / +127,319 | 338,163 / -180,746 |
| Eager47259+ (26) | 386,469 | +5,532 | +1.4 | 157,698 / +74,458 | 228,771 / -68,925 |
| ComTruise+ (27) | 348,540 | +5,724 | +1.6 | 142,149 / -24,444 | 206,391 / +30,168 |
| Tokor (3) | 164,086 | +21,106 | +12.9 | 30,358 / +17,189 | 133,728 / +3,917 |
| justdance (18) | 96,378 | +15,046 | +15.6 | 8,773 / +11,126 | 87,605 / +3,920 |
| getbipped (33) | 27,859 | +5,267 | +18.9 | 3,747 / +3,007 | 24,113 / +2,260 |

| strike kind | position | $ | P&L $ | ¢/$ |
|---|---|---|---|---|
| dip | short touch | 1,115,356 | -253,206 | -22.7 |
| dip | long touch | 484,016 | +261,211 | +54.0 |
| reach | short touch | 939,076 | +111,382 | +11.9 |
| reach | long touch | 293,206 | -96,986 | -33.1 |

- They are mostly **short** touch (73% of their dollars buy No), the opposite side from DT1's trades, and on the daily BTC/ETH markets they made about +$25k on $2.8M: nothing special. Their leaderboard profits come from elsewhere (weekly, monthly and "before 2027" touch markets) and from the accounting.
- By position, the same tide as in DT1: long dips +54¢/$, short dips −23¢/$, long reaches −33¢/$, short reaches +12¢/$. In those weeks the direction decided everything.

### M2 (descriptive): do makers earn the spread before the window opens?
Maker fills at least 5 s before the window opens, each turned into "bought a token at q" and held to settlement (no fee; census 11-14..12-01):

| market | price q | fills | shares | shares/day | ¢/share to settlement | 90% CI (window bootstrap) | days + | share of the 5 largest wallets |
|---|---|---|---|---|---|---|---|---|
| BTC 5m | [0.470, 0.495) | 278,460 | 4,559,543 | 253,308 | -0.94 | [-2.11, +0.17] | 28% of 18 | 25% |
| BTC 5m | [0.495, 0.505) | 122,351 | 1,983,157 | 110,175 | +0.83 | [-0.31, +2.04] | 56% of 18 | 29% |
| BTC 5m | [0.505, 0.530) | 80,833 | 1,561,927 | 86,774 | +1.43 | [-0.33, +3.11] | 67% of 18 | 25% |
| BTC 15m | [0.470, 0.495) | 31,288 | 399,315 | 22,184 | -1.90 | [-3.91, +0.20] | 33% of 18 | 54% |
| BTC 15m | [0.495, 0.505) | 13,141 | 157,388 | 8,744 | -0.31 | [-2.98, +2.39] | 39% of 18 | 46% |
| BTC 15m | [0.505, 0.530) | 10,048 | 165,640 | 9,202 | -1.25 | [-4.73, +2.19] | 50% of 18 | 47% |
| ETH 5m+15m | [0.470, 0.495) | 47,241 | 466,550 | 25,919 | -1.07 | [-2.42, +0.31] | 28% of 18 | 66% |
| ETH 5m+15m | [0.495, 0.505) | 13,230 | 115,150 | 6,397 | -1.62 | [-3.47, -0.01] | 33% of 18 | 56% |
| ETH 5m+15m | [0.505, 0.530) | 18,364 | 198,912 | 11,051 | +0.10 | [-1.51, +1.80] | 39% of 18 | 43% |
| alts 5m+15m | [0.470, 0.495) | 19,407 | 141,820 | 7,879 | +0.09 | [-1.45, +1.70] | 60% of 10 | 67% |
| alts 5m+15m | [0.495, 0.505) | 2,711 | 22,807 | 1,267 | +0.72 | [-2.09, +3.51] | 50% of 10 | 68% |
| alts 5m+15m | [0.505, 0.530) | 4,086 | 33,181 | 1,843 | +0.22 | [-2.16, +2.79] | 50% of 10 | 53% |

Lead time of these fills (s before the open), p10/p50/p90: [19.0, 62.0, 295.0]; all assets, q in [0.47, 0.53): 641,160 fills, 544,744 shares/day, -0.21¢/share.

No. Fills below 49.5¢ lose about a cent on every market type, fills at 50¢ are within noise of zero, and the flow is concentrated (the five largest wallets take 25–68% of it).

### Validation reads used to fill the shadow slots (each read once)
No rule reached the bar, so by the brief the slots go to the rules with the highest validation lower bound. For each plan I read validation once, for the dev cell with the highest lower bound:

| Rule, cell | Dev net ¢/share [90% CI], fills | Validation net ¢/share [90% CI], fills | Validation lower bound | Slot |
|---|---|---|---|---|
| DT1 (touch), gap ≥ 5¢ at 20 h | +21.13 [+7.92, +33.74], 52 | +24.52 [+2.74, +41.77], 38 | +2.74 | **shadow `dt1-SUB-BAR`** (from 01:14, in W6's place) |
| DV1, gap ≥ 5¢ at 3 h | +13.13 [+3.23, +22.45], 44 | +10.23 [−2.09, +22.29], 21 | −2.09 | **shadow `dv1-SUB-BAR`** |
| W3, 15m, 240 s left, ask ≤ 10¢, BTC+ETH | −0.52 [−1.33, +0.34], 1,153 | −1.88 [−2.93, −0.72], 374 | −2.93 | **shadow `w3-SUB-BAR`** |
| W1, 180 s left, move > 10 bp, ask 60–75¢ | +10.08 [+0.65, +19.68], 44 | +4.60 [−11.96, +20.35], 19 | −11.96 | not started: BTC 5m with a Binance condition is closed until 12-14 (rule 4) |
| W6, BTC 15m, 10 s before the open, ≥ 2 bp | +4.52 [+0.25, +8.64], 364 | −7.73 [−13.67, −1.76], 191 | −13.67 | shadow `w6-SUB-BAR` 00:30–01:14, then replaced by DT1 |
| W5 / W5b ladders | all cells negative | not read | — | not eligible: maker rules need a queue model a paper shadow cannot give |

W3 ranks second only because its loss is small and tightly measured. It is a rule that loses; its shadow is worth having for one thing, the survival of 1–10¢ quotes on a feed with stall detection.

| cell | signals | fills | still fillable at +1 s | ¢/share at the seen ask (all signals) | net ¢/share at +1 s | 90% CI | win | mean paid | days + | clears |
|---|---|---|---|---|---|---|---|---|---|---|
| L180 r(10,inf] ask[0.60,0.75) | 26 | 19 | 73% | +4.30 | +4.60 | [-11.96, +20.35] | 73.7% | 0.680 | 67% of 6 | no |

| cell | signals | fills | still fillable at +1 s | ¢/share at the seen ask (all signals) | net ¢/share at +1 s | 90% CI | win | mean paid | days + | clears |
|---|---|---|---|---|---|---|---|---|---|---|
| 15m L240 ask(0.00,0.10] btc+eth | 408 | 374 | 92% | -1.70 | -1.88 | [-2.93, -0.72] | 1.9% | 0.036 | 0% of 5 | no |

## 4b. Part E: the three shadows

| Service (tmux window in `-L research`, session `shadows`) | Rule | Bar status | Started (UTC) | 20-minute test before the start | Log |
|---|---|---|---|---|---|
| `dt1-SUB-BAR` | DT1: Deribit-implied touch probability vs Polymarket daily touch markets (BTC, ETH); paper buy of Yes or No at the real ask when model − mid ≥ 3¢ at 20/16/12/8/4/2 h before the end (frozen cell: ≥ 5¢ at 20 h); a quote row per market per minute | **SUB-BAR** (validation +24.52¢ [+2.74, +41.77] on 38 trades; under 150 trades; profit is dip-Yes buys in a falling month) | 12-09 01:14 | 21 min: 27 rows/min, 1 socket, 0 reconnects, 0 errors, 0.60 MB/hour; 54 decisions (27 forced by `--selftest`, 27 at the real 4 h mark), 2 signals, both filled at +1 s | `~/shadows/dt1-SUB-BAR/` |
| `dv1-SUB-BAR` | DV1: Deribit-implied probability vs Polymarket daily "above K" markets; same mechanics at 24/12/6/3/1 h (frozen cell: ≥ 5¢ at 3 h) | **SUB-BAR** (validation +10.23¢ [−2.09, +22.29] on 21 trades; forecast test not significant; trend-confounded) | 12-09 00:30 | 20 min: 23 rows/min, 0 reconnects, 0 errors, 0.47 MB/hour, 41 MB RAM; signal path exercised with `--selftest` (1 signal, filled at +1 s) | `~/shadows/dv1-SUB-BAR/` |
| `w3-SUB-BAR` | W3: BTC and ETH 15m, 240 s before the end, buy any side offered at ≤ 10¢ | **SUB-BAR** (validation −1.88¢ [−2.93, −0.72]) | 12-09 00:30 | 21 min: ~2 rows/min, 4 market sockets for 4 windows (0 reconnects), 0 errors, 0.02 MB/hour, 40 MB RAM; 2 decisions, no signal (nothing at ≤ 10¢) | `~/shadows/w3-SUB-BAR/` |

- `w6-SUB-BAR` (W6, BTC 15m head start; validation −7.73¢) ran from 00:30 to 01:14 UTC and was stopped when DT1 took its slot: 2 decisions, no signal in the real run (its test run had 1 signal, filled at 58¢ at +1 s).
- Together about 26 MB a day (limit 300 MB).
- The tests ran in tmux windows with the output on screen rather than in my own foreground, so that I could keep working. The settlement step was checked separately (`common.resolution` on a closed and an open market), because the test runs ended before their windows settled.

- **Code and docs:** `shadow/` (framework copied from `rd3_live.py`: book, Gamma lookups, websocket loops; no order code), `docs/shadows.md` (what each tests, plan, fill model, first read ≥ 2026-12-17, bar, how to stop), `deploy/shadow-*-SUB-BAR.service` (for the operator; not installed), `tests/test_overnight_1208.py` (10 tests, all pass).
- **Fill model:** hypothetical 5-share taker buy, limit = seen ask + 1¢, filled at the ask shown 1,000 ms later if ≤ limit with ≥ 5 shares, and never on a feed that has been silent for 2 s (a PING goes out every second, so a silent socket is detected). The book at +250, +500 and +2,000 ms is logged beside it.
- **`Linger=no`:** they run in `tmux -L research`, session `shadows`. A reboot or killing that tmux server stops them; nothing restarts them.

### First description of the real quotes (not a read of the shadows' results)
Real quotes from the shadows' minute rows, 2026-12-09 00:30 → 06:07 UTC (two-sided quotes with the mid between 5¢ and 95¢ only):

| market type | hours before the end | quote rows | markets | median spread (¢) | p75 | p90 | share ≤ 2¢ | median size at the ask (shares) |
|---|---|---|---|---|---|---|---|---|
| above K (dv1) | 6–12 | 140 | 3 | 0.7 | 1.4 | 1.8 | 95% | 214 |
| above K (dv1) | 12–18 | 674 | 3 | 1.0 | 1.7 | 2.2 | 86% | 265 |
| touch (dt1) | 0–6 | 237 | 3 | 2.0 | 3.0 | 4.0 | 64% | 31 |
| touch (dt1) | 18–25 | 907 | 17 | 1.0 | 4.0 | 7.0 | 68% | 167 |

- **Above-K markets:** the median spread is 0.7–1.0¢, so the backtests' 1¢ half-spread was about twice the real cost near the money.
- **Touch markets:** median 1–2¢ but a quarter of the quotes are 3–4¢ wide and a tenth 4–7¢. A 1¢ half-spread is right at the median and too kind in the tail; DT1's +3.9¢ on the flat months does not survive a 2¢ half-spread on a third of its trades. Five and a half hours of one night; the 12-17 read has the full week.

Shadow status at 2026-12-09 07:36 UTC (from the last heartbeat of each; the counters of dt1 and dv1 restarted at 05:13 UTC; `shadow/summary.py` counts from the logs):

| shadow | running | decisions | signals | fills at +1 s | settled | errors or stale | market sockets opened | MB/hour | free GiB |
|---|---|---|---|---|---|---|---|---|---|
| `dt1-SUB-BAR` | yes | 0 | 0 | 0 | 2 | 1 | 2 | 0.608 | 85.2 |
| `dv1-SUB-BAR` | yes | 0 | 0 | 0 | 0 | 2 | 3 | 0.447 | 85.2 |
| `w3-SUB-BAR` | yes | 54 | 29 | 29 | 29 | 0 | 58 | 0.027 | 85.2 |

## 5. Part D: own ideas

| # | Idea | Plan | Result |
|---|---|---|---|
| D6 | Deribit-implied **touch** probability vs Polymarket daily touch markets (DT1) | `frozen/DT1_plan.json`, `DT1_pick.json` | **Not at the bar.** November validation +24.52¢/share [+2.74, +41.77] on 38 trades, but that was mostly the trend: on the flat months before (DT1b, Sep–Oct, registered and read once) the rule makes **+3.92¢ [−0.25, +8.03] on 257 trades, 47% of event-days positive**. `SUB-BAR` shadow. Details below |
| D1 | Deribit-implied probability vs Polymarket daily strike markets (DV1) | `frozen/DV1_plan.json`, `DV1b_plan.json` | **Not passed, and closed as an edge by the out-of-regime read:** Sep–Oct −5.33¢ [−11.24, +0.58] on 113 trades; the model's log-loss is worse than the market's. Its `SUB-BAR` shadow keeps running as a spread recorder. Details below |
| D7 | "Upside is overpriced on the daily crypto markets" (pattern seen in the Sep–Dec samples) | `frozen/B1_plan.json` | **Closed for the above-K markets by an out-of-sample read:** buying No on every market 24 h out in June–August (BTC +7%, ETH +23%) made −3.18¢ [−9.15, +2.91] on 157 trades; Yes was underpriced by 2¢. The pattern was each sample's drift |
| D2 | Perp continuation after the R-D3 burst (D2P) | `frozen/D2P_plan.json` | **Closed at dev, 0 of 24 cells** (§2). The burst is fully in Binance's price one second later: what R-D3 earns on paper is a Polymarket quote that has not moved, not a forecast |
| D3 | Funding carry with a Lighter leg (D3F) | `frozen/D3F_plan.json` | **Closed at dev, 0 of 24 cells** (§2) |
| D4 | 1h/4h TWAP series | model written only (`~/hourly-rec` not read) | See below |
| D5 | Head start against the TWAP strike before the open | `frozen/W6_plan.json` | Came out of the wallet scout; **failed validation** (§4) |

### D6 / DT1: daily touch markets ("What price will Bitcoin hit on <date>?") against Deribit
- **Where it came from:** the wallet scout. The public crypto leaderboard's real winners put 50–100% of their dollars into touch markets (§4). Each event has 14–16 strikes, reach and dip, resolves Yes at the first Binance 1m high or low through the strike within the ET day, trades about $1.3M a day on BTC, and charges 0.01·p(1−p).
- **Data:** 1,110 markets, 11-01..12-07 (Gamma, CLOB price history at 10-minute steps), the Deribit option trades and Binance 1m candles (with highs and lows). 1,199 samples at 20 / 16 / 12 / 8 / 4 / 2 h before the end with the price between 5¢ and 95¢ and the strike not yet touched. Dev = 48 event-days, validation = 26.
- **Model:** touch probability of a log-normal path, vol from recent Deribit trades near the strike (same vol code as DV1).
- **As frozen:** every one of the 18 dev cells is positive (+1.5 to +46.6¢/share); none has 150 trades. Forecast test on validation: the blend's log-loss is 0.0476 below the market's, 90% CI [−0.0988, −0.0007], so it passes. Rule cell (gap ≥ 5¢ at 20 h; picked among cells with ≥ 50 dev trades, see `DT1_pick.json`): dev +21.13¢ [+7.92, +33.74] on 52 trades; **validation, read once, +24.52¢ [+2.74, +41.77] on 38 trades**, 53% of event-days positive.
- **What I found wrong with my own test after the read.** The Polymarket price point is on average 10 minutes older than the spot price the model used (up to 20). That favours the model. With both taken at the price point's timestamp (post-hoc, same code, `DT1_SYNC=1`):
  - forecast test, validation: −0.0286 [−0.0818, +0.0199]: **no longer significant**;
  - the frozen cell: dev +10.38¢ [−2.55, +25.39] on 33 trades, validation +31.53¢ [+7.32, +48.61] on 27;
  - one trade per market at the first gap ≥ 3¢: dev +7.70¢ [+0.53, +14.97] on 161 trades, validation +12.69¢ [+4.13, +21.11] on 122 (62% of event-days positive); at ≥ 5¢: +9.23¢ [+0.14, +18.93] on 88 and +14.21¢ [+1.27, +27.15] on 72.
- **The split that decides how to read it** (post-hoc table below): the profit is the **dip-Yes buys**, +15.0¢ on 102 trades (dev) and +17.2¢ on 74 (validation). Over the same weeks every dip sample resolved 14.7¢ and 12.7¢ above its price, so buying any dip blindly made about the same. The model's **reach-Yes buys lost** 9.2¢ and 7.3¢ (23 and 20 trades); reach-No buys made +0.2¢ and +17.3¢. The model did lean the right way (it put dips 3¢ above the market and reaches level with it, which is what the options' downside skew says), but a 30% fall in five weeks is enough to explain the result without it.
- **Why it is not a candidate.** (1) Under 150 trades in every frozen cell. (2) One regime, one direction, as above. (3) Skewed payoff (paid 23–35¢, won 33–59%): event-days positive near 50%, bar 60%. (4) Mid + 1¢ is assumed; tonight's live quotes near the money are 1¢ wide. (5) The forecast test passes only with the stale price points.
- **DT1b, the out-of-regime test (frozen `DT1b_plan.json`, read once):** the rule registered for the shadow (first gap ≥ 5¢ per market, model and price at the same timestamp) on the 1,830 markets of 09-01..10-31, when BTC went from $78.7k to $77.5k. **+3.92¢/share [−0.25, +8.03], 257 trades, 36% won at a mean price of 32¢, 47% of 111 event-days positive: fails the bar** (lower bound not above 0, days under 60%). At ≥ 3¢: +3.87¢ [+0.65, +7.12] on 414 trades, 57% of days. The model's log-loss equals the market's (−0.0021 [−0.0102, +0.0057]); the blend with November's coefficients is worse than the market (+0.0132).
- **So:** November's +21 to +25¢ was mostly the fall. What is left is about +4¢ a share before the real spread, not significant at the registered threshold. One pattern holds in both regimes and is not the model's doing: dip strikes resolved above their price (+5.8¢ in Sep–Oct, +13 to +15¢ in November) and reach strikes below it (−4.3¢, −6 to −9¢). The crowd pays up for upside touches and underpays downside ones, or both samples drifted down; the shadow's `quote` rows will show which (see docs/shadows.md).

samples 1511, event-days 122, markets 586, dates 2026-09-02..2026-11-01; BTC spot first/last sample 78,654 / 77,534

| strike kind | samples | outcome − price (¢) | model − price (¢) |
|---|---|---|---|
| dip | 756 | +5.8 | +1.7 |
| reach | 755 | -4.3 | +2.1 |

Forecast, coefficients from the November dev set: blend − market log-loss +0.0132 [-0.0042, +0.0283]; model alone − market -0.0021 [-0.0102, +0.0057]

| threshold | trades | net ¢/share | 90% CI (event-day bootstrap) | win | mean paid | event-days + | clears the bar |
|---|---|---|---|---|---|---|---|
| 0.05 (the registered cell) | 257 | +3.92 | [-0.25, +8.03] | 36% | 0.32 | 47% of 111 | no |
| 0.03 (beside it) | 414 | +3.87 | [+0.65, +7.12] | 38% | 0.34 | 57% of 122 | no |

| threshold | strike kind | side bought | trades | net ¢/share | win | mean paid |
|---|---|---|---|---|---|---|
| 0.05 | dip | No | 25 | -5.1 | 68% | 0.73 |
| 0.05 | dip | Yes | 105 | +6.5 | 30% | 0.23 |
| 0.05 | reach | No | 16 | +23.9 | 88% | 0.63 |
| 0.05 | reach | Yes | 111 | +0.6 | 27% | 0.26 |
| 0.03 | dip | No | 34 | -2.5 | 71% | 0.73 |
| 0.03 | dip | Yes | 165 | +7.0 | 30% | 0.23 |
| 0.03 | reach | No | 42 | +13.0 | 83% | 0.70 |
| 0.03 | reach | Yes | 173 | -0.1 | 27% | 0.27 |

- **What would make it real:** the same sign in a flat or rising week, and on reach strikes. Live tonight the pattern is still there: Polymarket's touch prices sit below the option-implied touch probability on the near strikes, most early in the day. Live at 00:53 UTC with 4 h left: ETH dip to 1,400: model 17.5%, market 11 / 12¢; BTC dip to 46k: model 8.7%, market 4 / 5¢.
- **Next:** shadow `dt1-SUB-BAR` (real bid/ask each minute; paper trades at the real ask, filled at +1 s). Read as registered in `docs/shadows.md`: first signal per market with a gap ≥ 5¢, 150 settled fills or 2027-01-31.

dev: samples 739, event-days 48, blend fitted on dev a=+0.117 b=+0.926 c=+1.555
mean |p_model - p_pm| = 0.039; corr = 0.960; mean (p_model - p_pm) = +0.017; mean (y - p_pm) = +0.060; reach share 41%
benchmark, always buy No at mid + 1c: -7.14 c/share on 739 samples

| horizon h | samples | log-loss PM | log-loss model | log-loss blend | blend − PM | 90% CI (event-day bootstrap) |
|---|---|---|---|---|---|---|
| all | 739 | 0.5292 | 0.5019 | 0.4923 | -0.0369 | [-0.0727, -0.0049] |
| 20 | 238 | 0.5405 | 0.5169 | 0.5062 | -0.0343 | [-0.0699, -0.0031] |
| 16 | 212 | 0.5585 | 0.5446 | 0.5296 | -0.0288 | [-0.0612, +0.0025] |
| 12 | 137 | 0.4742 | 0.4468 | 0.4501 | -0.0241 | [-0.0853, +0.0302] |
| 8 | 87 | 0.5302 | 0.4681 | 0.4523 | -0.0780 | [-0.1656, +0.0030] |
| 4 | 46 | 0.4945 | 0.4824 | 0.4692 | -0.0254 | [-0.0816, +0.0300] |

| theta | h | trades | net ¢/share | 90% CI | win | mean paid | event-days + | Yes buys: n, ¢ | No buys: n, ¢ | clears |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.03 | 20 | 113 | +15.99 | [+7.82, +24.68] | 51.3% | 0.352 | 65% of 46 | 89, +18.5 | 24, +6.8 | no |
| 0.03 | 16 | 89 | +10.12 | [+0.05, +20.18] | 56.2% | 0.459 | 56% of 41 | 46, +20.1 | 43, -0.5 | no |
| 0.03 | 12 | 70 | +11.60 | [+0.53, +22.57] | 47.1% | 0.354 | 49% of 39 | 55, +11.3 | 15, +12.7 | no |
| 0.03 | 8 | 41 | +21.22 | [+7.52, +33.55] | 53.7% | 0.323 | 45% of 29 | 37, +25.1 | 4, -15.1 | no |
| 0.03 | 4 | 17 | +12.49 | [+1.67, +24.84] | 64.7% | 0.521 | 73% of 15 | 10, +12.7 | 7, +12.2 | no |
| 0.03 | 2 | 13 | +10.36 | [-8.89, +27.47] | 76.9% | 0.664 | 75% of 12 | 5, +24.8 | 8, +1.3 | no |
| 0.05 | 20 | 52 | +21.13 | [+7.92, +33.74] | 55.8% | 0.345 | 58% of 31 | 43, +22.6 | 9, +14.0 | no |
| 0.05 | 16 | 25 | +2.64 | [-12.08, +18.20] | 44.0% | 0.412 | 37% of 19 | 11, +8.6 | 14, -2.1 | no |
| 0.05 | 12 | 45 | +9.91 | [-3.82, +23.17] | 44.4% | 0.344 | 46% of 28 | 36, +10.1 | 9, +9.3 | no |
| 0.05 | 8 | 29 | +23.76 | [+7.64, +38.17] | 51.7% | 0.278 | 46% of 24 | 29, +23.8 | 0, – | no |
| 0.05 | 4 | 10 | +14.02 | [-4.38, +33.23] | 50.0% | 0.358 | 56% of 9 | 9, +14.9 | 1, +5.8 | no |
| 0.05 | 2 | 11 | +13.00 | [-10.27, +31.63] | 81.8% | 0.687 | 80% of 10 | 4, +36.0 | 7, -0.1 | no |
| 0.08 | 20 | 13 | +8.19 | [-11.07, +34.78] | 46.2% | 0.378 | 50% of 10 | 11, +18.4 | 2, -47.7 | no |
| 0.08 | 16 | 5 | +1.48 | [-33.31, +34.87] | 40.0% | 0.383 | 40% of 5 | 1, +72.3 | 4, -16.2 | no |
| 0.08 | 12 | 22 | +14.37 | [+0.03, +28.78] | 45.5% | 0.309 | 56% of 16 | 20, +8.9 | 2, +69.3 | no |
| 0.08 | 8 | 18 | +23.64 | [+2.29, +44.04] | 50.0% | 0.262 | 44% of 16 | 18, +23.6 | 0, – | no |
| 0.08 | 4 | 6 | +7.38 | [-20.60, +37.89] | 33.3% | 0.258 | 40% of 5 | 6, +7.4 | 0, – | no |
| 0.08 | 2 | 5 | +46.61 | [+33.48, +64.14] | 100.0% | 0.532 | 100% of 5 | 3, +56.2 | 2, +32.3 | no |

Validation, read once (frozen version):

val: samples 460, event-days 26, blend fitted on dev a=+0.117 b=+0.926 c=+1.555
mean |p_model - p_pm| = 0.036; corr = 0.970; mean (p_model - p_pm) = +0.013; mean (y - p_pm) = +0.027; reach share 46%
benchmark, always buy No at mid + 1c: -3.80 c/share on 460 samples

| horizon h | samples | log-loss PM | log-loss model | log-loss blend | blend − PM | 90% CI (event-day bootstrap) |
|---|---|---|---|---|---|---|
| all | 460 | 0.5109 | 0.4752 | 0.4633 | -0.0476 | [-0.0988, -0.0007] |
| 20 | 150 | 0.6052 | 0.5743 | 0.5551 | -0.0501 | [-0.1147, +0.0081] |
| 16 | 130 | 0.5335 | 0.4981 | 0.4813 | -0.0522 | [-0.1255, +0.0175] |
| 12 | 86 | 0.4818 | 0.4231 | 0.4147 | -0.0671 | [-0.1665, +0.0238] |
| 8 | 61 | 0.4322 | 0.4154 | 0.4126 | -0.0196 | [-0.0824, +0.0423] |
| 4 | 20 | 0.2568 | 0.2149 | 0.2077 | -0.0491 | [-0.1206, +0.0068] |

| theta | h | trades | net ¢/share | 90% CI | win | mean paid | event-days + | Yes buys: n, ¢ | No buys: n, ¢ | clears |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.05 | 20 | 38 | +24.52 | [+2.74, +41.77] | 57.9% | 0.332 | 53% of 15 | 33, +25.8 | 5, +16.1 | no |

Post-hoc check with model and market price at the same timestamp (dev, then the validation cell):

dev: samples 741, event-days 48, blend fitted on dev a=+0.135 b=+0.924 c=+1.452
mean |p_model - p_pm| = 0.029; corr = 0.986; mean (p_model - p_pm) = +0.017; mean (y - p_pm) = +0.061; reach share 41%
benchmark, always buy No at mid + 1c: -7.24 c/share on 741 samples

| horizon h | samples | log-loss PM | log-loss model | log-loss blend | blend − PM | 90% CI (event-day bootstrap) |
|---|---|---|---|---|---|---|
| all | 741 | 0.5294 | 0.5137 | 0.5056 | -0.0238 | [-0.0548, +0.0045] |
| 20 | 238 | 0.5405 | 0.5246 | 0.5174 | -0.0231 | [-0.0544, +0.0063] |
| 16 | 212 | 0.5585 | 0.5480 | 0.5335 | -0.0250 | [-0.0518, -0.0001] |
| 12 | 137 | 0.4742 | 0.4557 | 0.4600 | -0.0142 | [-0.0670, +0.0316] |
| 8 | 88 | 0.5323 | 0.5139 | 0.5085 | -0.0238 | [-0.0818, +0.0320] |
| 4 | 46 | 0.4945 | 0.4784 | 0.4587 | -0.0359 | [-0.0894, +0.0155] |
| 2 | 20 | 0.5333 | 0.4971 | 0.4754 | -0.0579 | [-0.1973, +0.0694] |

| theta | h | trades | net ¢/share | 90% CI | win | mean paid | event-days + | Yes buys: n, ¢ | No buys: n, ¢ | clears |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.03 | 20 | 77 | +13.74 | [+3.78, +25.05] | 36.4% | 0.225 | 48% of 42 | 75, +13.7 | 2, +15.6 | no |
| 0.03 | 16 | 54 | +9.28 | [-1.91, +20.64] | 53.7% | 0.442 | 58% of 33 | 28, +20.9 | 26, -3.2 | no |
| 0.03 | 12 | 68 | +4.98 | [-4.29, +14.90] | 35.3% | 0.301 | 44% of 41 | 63, +3.8 | 5, +19.5 | no |
| 0.03 | 8 | 45 | +10.95 | [-1.56, +22.47] | 46.7% | 0.356 | 41% of 34 | 39, +13.1 | 6, -3.1 | no |
| 0.03 | 4 | 16 | +11.83 | [-3.13, +27.88] | 56.2% | 0.443 | 56% of 16 | 11, +14.8 | 5, +5.3 | no |
| 0.03 | 2 | 12 | +8.83 | [-11.46, +27.23] | 75.0% | 0.660 | 73% of 11 | 5, +25.3 | 7, -3.0 | no |
| 0.05 | 20 | 33 | +10.38 | [-2.47, +24.77] | 33.3% | 0.228 | 42% of 24 | 33, +10.4 | 0, – | no |
| 0.05 | 16 | 10 | +3.35 | [-23.41, +28.00] | 50.0% | 0.464 | 44% of 9 | 4, +25.1 | 6, -11.1 | no |
| 0.05 | 12 | 41 | +12.64 | [-0.07, +26.23] | 41.5% | 0.287 | 47% of 30 | 40, +12.7 | 1, +9.4 | no |
| 0.05 | 8 | 28 | +22.75 | [+8.38, +36.47] | 57.1% | 0.342 | 55% of 22 | 26, +22.9 | 2, +20.6 | no |
| 0.05 | 4 | 5 | +11.97 | [-19.35, +44.19] | 40.0% | 0.279 | 40% of 5 | 5, +12.0 | 0, – | no |
| 0.05 | 2 | 9 | +11.92 | [-13.06, +37.10] | 77.8% | 0.657 | 78% of 9 | 4, +37.8 | 5, -8.8 | no |
| 0.08 | 20 | 6 | +5.98 | [-29.37, +41.65] | 33.3% | 0.272 | 33% of 6 | 6, +6.0 | 0, – | no |
| 0.08 | 16 | 0 | – | – | – | – | – | – | – | no |
| 0.08 | 12 | 8 | +35.72 | [+4.92, +63.40] | 62.5% | 0.266 | 62% of 8 | 8, +35.7 | 0, – | no |
| 0.08 | 8 | 15 | +10.35 | [-7.85, +28.88] | 40.0% | 0.295 | 40% of 15 | 15, +10.3 | 0, – | no |
| 0.08 | 4 | 2 | – | – | – | – | – | – | – | no |
| 0.08 | 2 | 3 | – | – | – | – | – | – | – | no |

val: samples 462, event-days 26, blend fitted on dev a=+0.135 b=+0.924 c=+1.452
mean |p_model - p_pm| = 0.033; corr = 0.980; mean (p_model - p_pm) = +0.017; mean (y - p_pm) = +0.027; reach share 47%
benchmark, always buy No at mid + 1c: -3.87 c/share on 462 samples

| horizon h | samples | log-loss PM | log-loss model | log-loss blend | blend − PM | 90% CI (event-day bootstrap) |
|---|---|---|---|---|---|---|
| all | 462 | 0.5096 | 0.4855 | 0.4810 | -0.0286 | [-0.0818, +0.0199] |
| 20 | 151 | 0.6019 | 0.5688 | 0.5490 | -0.0529 | [-0.1068, +0.0002] |
| 16 | 130 | 0.5335 | 0.5109 | 0.5032 | -0.0303 | [-0.0910, +0.0285] |
| 12 | 86 | 0.4818 | 0.4622 | 0.4766 | -0.0052 | [-0.0922, +0.0717] |
| 8 | 61 | 0.4322 | 0.4096 | 0.4053 | -0.0268 | [-0.0925, +0.0375] |
| 4 | 20 | 0.2568 | 0.2522 | 0.2721 | +0.0153 | [-0.0374, +0.0565] |

| theta | h | trades | net ¢/share | 90% CI | win | mean paid | event-days + | Yes buys: n, ¢ | No buys: n, ¢ | clears |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.05 | 20 | 27 | +31.53 | [+7.32, +48.61] | 59.3% | 0.276 | 50% of 12 | 25, +32.4 | 2, +20.3 | no |

Post-hoc, synchronised timestamps, one trade per market at the first gap ≥ 3¢:

| split | strike kind | side bought | trades | net ¢/share | win | mean paid |
|---|---|---|---|---|---|---|
| dev | dip | No | 4 | -22.1 | 50% | 0.72 |
| dev | dip | Yes | 102 | +15.0 | 39% | 0.24 |
| dev | reach | No | 32 | +0.2 | 69% | 0.68 |
| dev | reach | Yes | 23 | -9.2 | 17% | 0.26 |
| validation | dip | No | 2 | -13.4 | 50% | 0.63 |
| validation | dip | Yes | 74 | +17.2 | 41% | 0.23 |
| validation | reach | No | 26 | +17.3 | 92% | 0.75 |
| validation | reach | Yes | 20 | -7.3 | 20% | 0.27 |

| split | strike kind | all samples | outcome − price (¢) | model − price (¢) |
|---|---|---|---|---|
| dev | dip | 438 | +14.7 | +2.9 |
| dev | reach | 303 | -6.3 | +0.0 |
| validation | dip | 247 | +12.7 | +3.3 |
| validation | reach | 215 | -8.7 | -0.2 |

### D1 / DV1: daily "Bitcoin above K" and "Ethereum above K" markets against Deribit
- **Why here:** these markets resolve once a day (17:00 UTC, Binance 1m close), trade $0.1–1.8M per event, charge 0.01·p(1−p), and are priced over hours, not milliseconds. The live quotes seen tonight are 1–2¢ wide near the money.
- **Data:** 836 markets resolving 11-01..12-08 (Gamma), Polymarket price history at 10-minute steps, 627k Deribit option trades (public history), Binance 1m candles. 599 samples at 24 / 12 / 6 / 3 / 1 h before resolution with the Polymarket price between 5¢ and 95¢. Dev = events to 11-24 (368 samples, 48 event-days), validation = 11-25..12-08 (231 samples, 27 event-days).
- **Model:** N(d2) with the implied vol of recent Deribit trades near the strike, total variance interpolated between the two expiries around 17:00 UTC. No smile-slope term.
- **Forecast test (the bar for a forecasting model): not passed.** On validation the blend of model and market has a log-loss 0.0153 lower than the market's, 90% CI [−0.0509, +0.0221]. The model alone is better than the market at 24 h and 12 h and worse at 6 h and 3 h.
- **Rule test: no cell reaches 150 trades.** Dev cell with the highest lower bound (gap ≥ 5¢, 3 h before): +13.13¢/share [+3.23, +22.45] on 44 trades. Validation, read once: +10.23¢ [−2.09, +22.29] on 21 trades.
- **The catch:** BTC fell from about $67k to $47k over the sample. Buying No on every sample made +8.46¢ (dev) and +6.17¢ (validation) a share. 68–70% of the rule's trades are No buys, and its Yes buys lost 7.3¢ on dev (and made 10.8¢ on validation, 39 trades). Most of the measured edge is the trend, not the model.
- **Also assumed, not measured:** a 1¢ half-spread, and that the history's price is a mid one can trade around.
- **Same staleness flaw as DT1:** the Polymarket point is up to 20 minutes older than the spot used; not re-run, since the trend already explains the result.
- **DV1b, the out-of-regime test (frozen `DV1b_plan.json`, read once):** the rule registered for the shadow (first gap ≥ 5¢ per market, model and price at the same timestamp) on 1,342 markets resolving 09-01..10-31. **−5.33¢/share [−11.24, +0.58], 113 trades, 52% of event-days positive: fails.** Its Yes buys lost 10.9¢, its No buys made 0.8¢. The model alone is worse than the market: log-loss +0.0162 [+0.0057, +0.0269]. A plain N(d2) with strike-local vol does not beat this market; November was the trend.
- **What the flat months show instead:** Yes was overpriced by 5.6¢ on average, and buying No on every sample made +4.45¢/share. See D7.

samples 786, event-days 122, markets 286, dates 2026-09-01..2026-10-31; outcome − price -5.6¢; model − price -0.2¢; always buy No +4.45¢/share
model alone − market log-loss +0.0162 [+0.0057, +0.0269]

| threshold | trades | net ¢/share | 90% CI (event-day bootstrap) | win | mean paid | event-days + | Yes buys: n, ¢ | No buys: n, ¢ | clears the bar |
|---|---|---|---|---|---|---|---|---|---|
| 0.05 (the registered cell) | 113 | -5.33 | [-11.24, +0.58] | 60% | 0.65 | 52% of 86 | 59, -10.9 | 54, +0.8 | no |
| 0.03 (beside it) | 182 | -5.27 | [-9.89, -0.07] | 52% | 0.57 | 47% of 115 | 90, -11.1 | 92, +0.5 | no |

- **Next:** shadow `dv1-SUB-BAR` logs the real bid/ask every minute and takes the rule's trades on paper at the real ask (docs/shadows.md). A rising week is what separates the model from the trend.

dev: samples 368, event-days 48, blend coefficients fitted on dev a=-0.574 b=+0.864 c=+0.446
mean |p_model - p_pm| = 0.046; corr = 0.977; mean (p_model - p_pm) = -0.012; mean y - p_pm = -0.096

| horizon h | samples | log-loss PM | log-loss model | log-loss blend | blend − PM | 90% CI (event-day bootstrap) |
|---|---|---|---|---|---|---|
| all | 368 | 0.5120 | 0.5072 | 0.4716 | -0.0404 | [-0.0822, +0.0010] |
| 24 | 114 | 0.5277 | 0.5070 | 0.4817 | -0.0460 | [-0.1005, +0.0078] |
| 12 | 85 | 0.5594 | 0.5471 | 0.5330 | -0.0264 | [-0.0833, +0.0275] |
| 6 | 70 | 0.5112 | 0.5365 | 0.4820 | -0.0292 | [-0.0790, +0.0214] |
| 3 | 61 | 0.5538 | 0.5839 | 0.4665 | -0.0873 | [-0.1448, -0.0329] |
| 1 | 38 | 0.2929 | 0.2418 | 0.2930 | +0.0001 | [-0.0517, +0.0553] |

| theta | h | trades | net ¢/share | 90% CI | win | mean paid | event-days + | clears |
|---|---|---|---|---|---|---|---|---|
| 0.03 | 24 | 42 | +11.83 | [+1.61, +23.00] | 45.2% | 0.332 | 42% of 31 | no |
| 0.03 | 12 | 34 | +13.56 | [-0.70, +27.11] | 67.6% | 0.539 | 68% of 28 | no |
| 0.03 | 6 | 42 | -1.61 | [-10.34, +7.86] | 71.4% | 0.729 | 59% of 29 | no |
| 0.03 | 3 | 51 | +8.68 | [-1.04, +18.43] | 82.4% | 0.735 | 76% of 37 | no |
| 0.03 | 1 | 32 | +7.43 | [+0.00, +14.65] | 81.2% | 0.737 | 81% of 32 | no |
| 0.05 | 24 | 13 | +22.40 | [+1.22, +44.17] | 53.8% | 0.313 | 50% of 10 | no |
| 0.05 | 12 | 8 | +5.64 | [-20.83, +31.64] | 62.5% | 0.567 | 62% of 8 | no |
| 0.05 | 6 | 17 | +10.38 | [-3.08, +24.54] | 82.4% | 0.718 | 79% of 14 | no |
| 0.05 | 3 | 44 | +13.13 | [+3.23, +22.45] | 86.4% | 0.731 | 82% of 34 | no |
| 0.05 | 1 | 30 | +5.00 | [-2.64, +11.98] | 80.0% | 0.749 | 80% of 30 | no |
| 0.08 | 24 | 3 | – | – | – | – | – | no |
| 0.08 | 12 | 3 | – | – | – | – | – | no |
| 0.08 | 6 | 3 | – | – | – | – | – | no |
| 0.08 | 3 | 25 | +6.19 | [-11.10, +22.44] | 76.0% | 0.696 | 75% of 24 | no |
| 0.08 | 1 | 17 | +11.95 | [+2.60, +20.59] | 82.4% | 0.703 | 82% of 17 | no |

Validation (cell read once):

val: samples 231, event-days 27, blend coefficients fitted on dev a=-0.574 b=+0.864 c=+0.446
mean |p_model - p_pm| = 0.042; corr = 0.989; mean (p_model - p_pm) = -0.016; mean y - p_pm = -0.073

| horizon h | samples | log-loss PM | log-loss model | log-loss blend | blend − PM | 90% CI (event-day bootstrap) |
|---|---|---|---|---|---|---|
| all | 231 | 0.4044 | 0.3977 | 0.3892 | -0.0153 | [-0.0509, +0.0221] |
| 24 | 70 | 0.4430 | 0.4073 | 0.4143 | -0.0287 | [-0.0834, +0.0263] |
| 12 | 53 | 0.3797 | 0.3593 | 0.3298 | -0.0499 | [-0.0992, -0.0064] |
| 6 | 47 | 0.3949 | 0.4154 | 0.3995 | +0.0046 | [-0.0583, +0.0671] |
| 3 | 39 | 0.4637 | 0.4960 | 0.4682 | +0.0045 | [-0.0752, +0.0734] |
| 1 | 22 | 0.2568 | 0.2477 | 0.2902 | +0.0333 | [-0.0205, +0.0892] |

| theta | h | trades | net ¢/share | 90% CI | win | mean paid | event-days + | clears |
|---|---|---|---|---|---|---|---|---|
| 0.05 | 3 | 21 | +10.23 | [-2.09, +22.29] | 90.5% | 0.801 | 87% of 15 | no |

### D4: the model to fit at the H1 dev read (~12-16), written without reading `~/hourly-rec`
- **Settlement:** Up if TWAP60(end) ≥ TWAP60(start), where TWAP60 is the mean price of the preceding 60 s.
- **State at time t in the window:** S_t (Binance or Chainlink spot), K = TWAP60 at the start (known from `feeds-rec` `twap60`), τ = time to the end.
- **Fair value:** for τ > 60 s, P(Up) = Φ(ln(S_t / K) / (σ √(τ − c))). The final print is the average of the last 60 s; the average of a random walk over 60 s has the variance of a point price 40 s before the end ((τ − 60) + 60/3 = τ − 40), so c ≈ 40 s; fit c in [30, 50]. Inside the last 60 s, use the running average with the unknown remainder set to S_t, and the remaining variance of that average.
- **σ:** realised vol from 120 s Binance returns over the previous 2 h, scaled by an hour-of-day factor. Never from 1 s Chainlink returns (they are smoothed ×5.8).
- **Head start:** S at the open differs from K whenever the price moved in the minute before; it is already inside ln(S_t / K), so no drift term is added.
- **Test at the read:** log-loss of the model against the book mid on the dev days, by time left (first quarter, middle, last 5 min, last 60 s). A taker cell is selectable only where the model beats the mid on log-loss with the 90% CI excluding 0. W6 tonight says the 15m book already prices the head start at the open; the expectation for 1h/4h is the same.

### D7: "upside is overpriced on the daily crypto markets": a pattern in Sep–Dec, closed by June–August
| Sample | Market type | Outcome − price, upside leg | Downside leg | Blind trade against the crowd |
|---|---|---|---|---|
| **Jun–Aug (BTC +6.7%, ETH +23%), read once as B1** | above K | **Yes: +2.0¢** | — | **buy No on every market: −3.18¢/share [−9.15, +2.91], 157 trades** |
| Sep–Oct (BTC $78.7k → $77.5k) | above K | Yes: −5.6¢ | — | buy No on every sample: +4.45¢ |
| November dev / validation (BTC −30%) | above K | Yes: −9.6¢ / −7.3¢ | — | +8.46¢ / +6.17¢ |
| Sep–Oct | touch | reach: −4.3¢ | dip: +5.8¢ | not computed |
| November dev / validation | touch | reach: −6.3¢ / −8.7¢ | dip: +14.7¢ / +12.7¢ | buy No on every sample: −7.1¢ / −3.8¢ (dips dominate) |

- **What I saw first:** in every sample read up to 02:10 UTC, upside outcomes resolved below their price. That looked like a long bias of the crowd.
- **The test (frozen `B1_plan.json`, no parameter, months never looked at):** buy No on every above-K market priced 20–80¢, 24 h before resolution, at mid + 1¢. June–August, 1,974 markets, 157 trades: **−3.18¢/share [−9.15, +2.91], No won 46%, 48% of event-days positive. Fails.** In those rising months Yes was *under*priced by 2¢.
- **What decides these markets is the day's direction:** on days the coin rose the trade lost 35.9¢, on days it fell it made 38.5¢. The price is fair on average; each of my samples simply had a drift.
- **Consequence for DT1 and DV1:** the tide that carried them in November is not a standing bias. DT1's +3.9¢ on the flat months is what is left, and the touch asymmetry in that sample (dips +5.8¢, reaches −4.3¢) has no out-of-sample month to test it: daily touch events start in late August. It stays a forward benchmark in the shadow read (B2), with a low prior.

bitcoin: 73,684 on 06-01 → 78,625 on 08-31 (+6.7%)
ethereum: 2,007 on 06-01 → 2,470 on 08-31 (+23.0%)

events 176, markets 1974; share of trade days on which the coin rose over the 24 h: 55%

| set | trades | net ¢/share (No at mid + 1¢, after fee) | 90% CI (event-day bootstrap) | outcome − price of Yes (¢) | No won | event-days + | clears the bar |
|---|---|---|---|---|---|---|---|
| **B1: 24 h, price 20–80¢ (the registered cell)** | 157 | -3.18 | [-9.15, +2.91] | +2.0 | 46% | 48% of 146 | no |
|   bitcoin | 83 | -5.58 | [-13.46, +3.20] | +4.4 | 41% | 42% of 73 | no |
|   ethereum | 74 | -0.50 | [-10.42, +8.87] | -0.7 | 53% | 53% of 73 | no |
|   coin rose over the 24 h | 88 | -35.86 | [-40.88, -30.83] | +34.6 | 14% | 12% of 80 | no |
|   coin fell over the 24 h | 69 | +38.49 | [+32.85, +44.33] | -39.7 | 88% | 91% of 66 | no |
|   price 20–40¢ | 49 | -4.11 | [-15.50, +7.01] | +2.9 | 67% | 67% of 49 | no |
|   price 40–60¢ | 50 | -4.81 | [-16.03, +6.81] | +3.6 | 46% | 46% of 50 | no |
|   price 60–80¢ | 58 | -1.00 | [-10.47, +9.53] | -0.2 | 29% | 29% of 58 | no |
| 12 h, price 20–80¢ | 117 | -2.36 | [-9.62, +4.84] | +1.1 | 48% | 48% of 114 | no |
|   B1 in 2026-06 | 59 | +2.93 | [-7.99, +14.02] | -4.1 | 54% | 58% of 52 | no |
|   B1 in 2026-07 | 51 | -8.75 | [-19.60, +2.18] | +7.5 | 37% | 37% of 51 | no |
|   B1 in 2026-08 | 47 | -4.83 | [-15.51, +6.07] | +3.6 | 47% | 49% of 43 | no |

## 6. Frozen files, cells looked at, data read

| Plan | Committed before reading | Cells | Clear the bar | By chance (5% one-sided) | Data read |
|---|---|---|---|---|---|
| `frozen/D2P_plan.json` | yes (`D2P: freeze plan…`) | 24 × 2 cost models | 0 | ~1.2 per cost model | `~/shadow-rec` bn 11-14..29 (dev). Validation 11-30..12-05 not opened |
| `frozen/D3F_plan.json` | yes | 24 | 0 | ~1.2 | Public funding history 2026-08-01..10-31 (dev). 11-01..12-07 fetched, not evaluated |
| `frozen/W1_plan.json` | yes | 18 | 0 | ~0.9 | Snapshots BTC 5m 11-14..22 (dev). Validation 11-23..29 not opened |
| `frozen/W3_plan.json` | yes | 24 | 0 | ~1.2 | Snapshots, all assets, 11-14..29 (dev). Validation 12-01..05 not opened |
| `frozen/W5_plan.json`, `W5b_plan.json` | yes | 24 + 24 | 0 | ~2.4 | `tr` prints 11-14..29 (dev). Validation not opened |
| `frozen/W6_plan.json` | yes | 24 | 1 at dev, 0 after validation | ~1.2 | Open-time snapshots, all assets, 11-14..29 (dev; BTC 5m 11-14..22); validation read once for one cell: BTC 15m 12-01..05 |
| `frozen/DV1_plan.json` | yes | 15 rule cells + the forecast test | 0 (no cell has 150 trades) | ~0.75 | Events resolving 11-01..11-24 (dev); validation 11-25..12-08 read once: forecast test and one rule cell. Plus one descriptive check after the reads (Yes / No split and the always-buy-No benchmark) |
| `frozen/DT1_plan.json`, `DT1_pick.json` | yes (pick frozen after dev, before validation) | 18 rule cells + the forecast test | 0 at the bar (no cell has 150 trades); forecast test passes as frozen, not after the timestamp fix | ~0.9 | Events 11-01..11-24 (dev); validation 11-25..12-07 read once (forecast test, one cell). Post-hoc on both splits afterwards: synchronised timestamps, one trade per market, reach/dip split |
| `frozen/W7_plan.json` | yes | 12 | 0 | ~0.6 | Snapshots BTC 5m 11-14..22 (dev). Validation not opened |
| `frozen/DT1b_plan.json` | yes | 1 | 0 (+3.92¢ [−0.25, +8.03], 257 trades) | — | Events 09-01..10-31, read once; 3¢ threshold and splits reported beside it as the plan says |
| `frozen/DV1b_plan.json` | yes | 1 | 0 (−5.33¢ [−11.24, +0.58], 113 trades) | — | Events resolving 09-01..10-31, read once |
| `frozen/B1_plan.json` | yes | 1 | 0 (−3.18¢ [−9.15, +2.91], 157 trades) | — | Above-K events resolving 06-01..08-31, read once; splits reported as the plan lists |

- **Validation reads for the shadow slots (once each):** W1 `L180 r(10,inf] ask[0.60,0.75)` on 11-23..29; W3 `15m L240 ask(0.00,0.10] btc+eth` on 12-01..05.
- **Descriptive reads (no rule):** census `act` 11-14..12-01; fill context for `0x7d211801` (pm, tr, bn, BTC 5m, 11-14..12-01: the wallet's own fills only); snapshot sampler `out/snap` built for 11-14..12-05 on all assets, **BTC 5m not sampled after 11-29** (rule 4).
- **Not read:** `~/hourly-rec`, `~/rd3-res`, `~/mom-res`, `~/breakout-res`, anything `rd45`; no row of `0xc387c2a4` was looked at (it is in the census totals only).
- The `frozen_utc` stamps inside W1, W3, W5 are a few minutes ahead of the clock (written from my estimate); the commit times are the reference.

## 7. Disk, load, deviations, operator decisions

### Disk and load
- **Start 2026-12-08 23:05 UTC:** 88 GB free of 145 GB; RAM 3.8 GB (2.4 GB available); load 0.21.
- **End 2026-12-09 07:36 UTC:** 86 GB free; 2.0 GB RAM available; load 0.5. I wrote about 0.9 GB: `~/overnight-1208/out` 694 MB (snapshots, census tables, extracted wallet fills; not committed), `cache/` 207 MB (public API responses; not committed), `~/shadows` 7 MB. The rest of the 2 GB is the recorders' night. Limit was 2 GB; the 12 GB floor was never near.
- **Shadows:** about 26 MB a day together (limit 300 MB). `Linger=no`, so they run in `tmux -L research`, session `shadows`; a reboot stops them.
- **Recorders at the end, untouched by me:** `updown-rec`, `feeds-rec`, `hourly-rec` active and writing (`~/shadow-rec/2026-12-09` has `pm`, `bn`, `tr` for every hour); **`updown-act` still logs `rows=0` and has written no `act` file**; `feeds-rec` still writes `pmbook` only.
- Heavy jobs ran one at a time inside `systemd-run --user --scope -p MemoryMax=800M -p CPUQuota=80% nice -n 19`; none between 00:12 and 01:10 UTC. No OOM, no job killed.
- tmux: my sessions were all on `-L research` (`shadows` is the only one left). I did not touch the session named `overnight`.

### Deviations from the brief
1. The brief was not on the box at the start. Before it arrived I searched for it by filename and ran one `grep -i brief ~/.bash_history`, which returned no lines; nothing from the history was shown. I also ran `git -C <repo>` with `~` as the working directory. Neither was repeated after reading rules 1 and 7.
2. Worktree base: `origin/research/dublin-1125` is not a ref in this clone, so I branched from commit `998ae82`, which `git ls-remote` shows is that branch's remote tip.
3. Timing: Parts A and B were done by 23:15 UTC and Part C started at 23:20 instead of 02:00. The three shadows started at 00:30 (deadline 06:00). The loop then continued with more wallets and with DT1/DV1.
4. `docs/box-dublin.md` gives the `act` record as 106 bytes; `ACT_REC` is 92 bytes. Used 92.
5. Validation span: the brief says 12-01..12-07. Recorded data ends 12-05 13:59 UTC, the census ends 12-01, and BTC 5m is closed after 11-29 for Binance-conditioned rules. W1 and W7 use dev 11-14..22 and validation 11-23..29; the other up/down plans use 12-01..12-05.
6. Part B's web research was done by a subagent restricted to web search and fetch. Its quotes came through a page summariser.
7. W5 was mis-specified (orders left to the end); W5b is the corrected rule, frozen separately and counted as 24 more cells.
8. DT1: the plan's pick rule ("highest dev lower bound") would have chosen a cell with 5 trades. Before reading validation I restricted the pick to cells with ≥ 50 dev trades (`frozen/DT1_pick.json`).
9. DT1 and DV1 as frozen compare a Polymarket price up to 20 minutes old with a current spot price. Found after the DT1 validation read; the post-hoc synchronised version is reported beside the frozen one, and DT1b / DV1b use the synchronised version by registration.
10. Shadow tests ran in tmux windows, not in my foreground. Two of my own test processes outlived their tmux windows for a few minutes and wrote into a test directory; both were killed by PID. They never touched `~/shadows`.
11. Heavy-job rule: the two-day maker-markout job (M1) and the census passes ran inside the capped scope; network fetches and the shadow tests ran outside it (light). Nothing reading recordings ran between 00:12 and 01:10 UTC.
12. Shadows `dt1` and `dv1` were restarted at 05:13 UTC with a spread guard (quote no wider than 10¢ at a decision) and restart recovery (docs/shadows.md). The guard is not in the frozen plans: history had prices of traded markets, the live book at the open of a new market does not. No decision had been taken on a wide quote before the change.
13. **I looked at day-one shadow numbers once, at 07:36 UTC,** by running `shadow/summary.py` on the three logs to confirm that signals settle: W3 29 settled fills, −0.45¢/share; DT1 1 settled fill; DV1 none. That was a health check that showed results; it is not a read, changes nothing in the plans, and the registered reads (first on or after 12-17) stand. The earlier spread table used only `quote` rows.
14. Part A: one Tokyo brief was written (`briefs/tokyo-lp1.md`, Lighter perps), not one per row; HP1 and TL1H already have frozen plans on Tokyo.

### Operator decisions (questions I could not ask; conservative option taken)
1. **Restart `updown-act`?** Not done (rule 3). The census is missing from 12-01 20:00 UTC until someone restarts it.
2. **Does rule 4 bar a price-level rule (no Binance input) on BTC 5m books after 11-29?** Read strictly it bars only Binance-triggered rules. I sampled no BTC 5m book after 11-29 for any rule.
3. **W1 split moved inside the open days** (see deviation 5) rather than reading closed days or skipping validation.
4. **`0xc387c2a4` registered read (due ≥ 12-08):** not run; it is a registered read for the operator, and its census rows stop at 12-01 anyway.
5. **Third shadow slot.** The brief gives the slots to the highest validation lower bounds. That puts W3 (a rule that loses, tightly measured) ahead of W1 and W6, and DT1 ahead of all. I followed the rule literally: `dt1`, `dv1`, `w3`. If you would rather watch W6 or W1 than W3, the commands are in `docs/shadows.md` (W1 only from 12-14).
6. **W1 on BTC 5m before 12-14.** A live paper shadow of a Binance-conditioned BTC 5m taker rule during 11-30..12-13 is "evaluating" in the sense of rule 4. Not started.
7. **A fourth shadow.** Not started; the brief says three.
8. **DV1 shadow after DV1b.** The out-of-regime read says the DV1 model has no edge. I left its shadow running because it records the real bid/ask of the "above K" markets, which the D7 forward benchmark needs. Stop it if you only want candidates: `tmux -L research kill-window -t shadows:dv1-SUB-BAR`.
9. **Data API use.** I fetched public trades of 40 leaderboard wallets (up to 15,000 rows each) and price histories of about 5,100 markets, all cached under `cache/` (0.2 GB, not committed).

