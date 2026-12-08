# Overnight 2026-11-23 → 24: results read tonight and the two-box split

Follows `research-ledger.md` (review of 2026-11-23). Briefs: `overnight-1124-tokyo-brief.md`, `overnight-1124-dublin-brief.md`. Reports expected at `~/reports/2026-11-24-tokyo.md` and `~/reports/2026-11-24-dublin.md`. The ledger gets one update when both are in.

## Read tonight (Tokyo, June–July cache, 17,343 BTC 5m windows)

**Ledger read #1, bids below the best bid (`candle_count.py offset`): closed.**
- Joining the bid −2.42¢ strict / −2.20¢ loose per filled share; 7 ticks below −3.03 / −2.52. A fair synthetic market reads about −2 / −1.
- Same in both price bands: 40¢ and up −2.45 → −3.57 (10 ticks); under 40¢ flat at −2.3 to −2.5.
- 48 cells, all negative, z −8 to −80. A deeper bid fills only after a larger move against it.

**Ledger read #2, buy the side with the run once its bid confirms (`candle_count.py confirm`, taker, fee 0.05·p·(1−p)): closed.**
- Run of 3+, with the run: −0.32 to +0.18¢ at the trigger, −0.52 to −1.47¢ bought 500 ms later.
- Run of 5+, with the run, 70–85¢: +1.85 to +2.60¢ at the trigger (z 1.0–1.7), +0.90 to +1.95¢ at 500 ms (z 0.5–1.3), 416–555 buys. The four thresholds share windows; 56 cells were looked at; about 8 events a day.
- No-signal rows: the side against a run of 1–2 reads +1.37¢ at 55¢ at the trigger (z 2.7) and +0.02¢ at 500 ms. The side with it loses 0.7–1.7¢ (z −1.4 to −3.5). Whatever is there is gone in half a second.
- Not modelled: the 150 ms taker hold and quotes pulled during it.

**Ledger read #3, Lighter × Polymarket arb above 4¢:** `lighter_eval.py report --since 2026-11-13` was killed for memory before printing. First job in the Tokyo brief, with a per-day rewrite.

## Split

| Box | Why there | Tasks |
|---|---|---|
| Tokyo | June–July cache, Lighter data and engine, Binance history, one-touch and R-D3 live logs | T1 Lighter arb holdout · T2 two legs without communication (Lighter + Polymarket) · T3 level map on June–July · T4 1h/4h/daily markets · T5 R-D3 attempts vs book, one-touch replay, two-sided confirmation · T6 GitHub export |
| Dublin recorder | November recordings, census, feeds, earlier overnight code and reports | D0 old verdicts and recording preservation · D1 profitable wallets out of sample · D2 level map on November and final minute · D3 fee-cut reprice on alts · D4 Coinbase/Deribit/Chainlink lead atlas · D5 hour and regime conditioning, ladder, sim-vs-live, cost of volume · D6 GitHub export |

Shared between the boxes: the level-map grid (z × time left × volatility regime, 84 cells, plus named cell W for the `0xcca3d4` pattern), so a cell can be compared across June–July and November.

## Decisions taken in the briefs (operator may veto)
- **Embargo narrowed on Dublin.** Exchange data from 11-15 on may be used as levels and for the descriptive lead atlas. P&L of exchange-triggered rules stays banned, and registered results stay unread.
- **Research branches are pushed** where the box has write access; otherwise `git bundle` files in `~/export/` and laptop commands in the report. The Dublin box has had no GitHub write access.
- **No live orders, no service changes** on either box.

## Not in tonight's work (need the operator)
- Predict.fun: API key by Discord ticket.
- PolyBolt: API-only credentials for the gap-free TWAP.
- A recorder for 1h/4h/daily markets: service change; the Tokyo session writes the spec only.
- NEX sandbox access.
- Registered reads on 11-29 (R-D1, R-D2, R-D3 shadow) and ~12-02 (R-D4, R-D5).
