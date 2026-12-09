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

@@table w1_val

@@table w3_val

## 4b. Part E: the three shadows

@@table e_shadows

- **Code and docs:** `shadow/` (framework copied from `rd3_live.py`: book, Gamma lookups, websocket loops; no order code), `docs/shadows.md` (what each tests, plan, fill model, first read ≥ 2026-12-17, bar, how to stop), `deploy/shadow-*-SUB-BAR.service` (for the operator; not installed), `tests/test_overnight_1208.py` (10 tests, all pass).
- **Fill model:** hypothetical 5-share taker buy, limit = seen ask + 1¢, filled at the ask shown 1,000 ms later if ≤ limit with ≥ 5 shares, and never on a feed that has been silent for 2 s (a PING goes out every second, so a silent socket is detected). The book at +250, +500 and +2,000 ms is logged beside it.
- **`Linger=no`:** they run in `tmux -L research`, session `shadows`. A reboot or killing that tmux server stops them; nothing restarts them.

### First description of the real quotes (not a read of the shadows' results)
@@table e_spreads

- **Above-K markets:** the median spread is 0.7–1.0¢, so the backtests' 1¢ half-spread was about twice the real cost near the money.
- **Touch markets:** median 1–2¢ but a quarter of the quotes are 3–4¢ wide and a tenth 4–7¢. A 1¢ half-spread is right at the median and too kind in the tail; DT1's +3.9¢ on the flat months does not survive a 2¢ half-spread on a third of its trades. Five and a half hours of one night; the 12-17 read has the full week.

@@table e_status
