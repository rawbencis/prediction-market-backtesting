## 3. Part B: re-test list for the new backend

Full list, sources and the day-0 checklist: **`reports/dublin/2026-12-08-nex-retest-list.md`**.

- **What is confirmed for 12-14** (Polymarket changelog, 11-11): `associate_trades` deprecated on order and trade responses; `GET /data/orders` needs `market` with `asset_id`; `GET /orders` loses the `asset_id` / `token_id` filters.
- **What is reported but not confirmed by Polymarket:** the "Nex" engine goes live 12-14 06:00–08:00 UTC with a 2 h trading pause; sandbox p99 order latency 1,392 ms → 6.8 ms, cancel 716 ms → 3.9 ms. Polymarket "will evaluate" whether to keep the taker delay.
- **The taker delay is 150 ms today** (changelog 09-04) and no source says it changes. Our ~1 s send→ack at signal time is therefore mostly engine queueing, which is what Nex is reported to remove. Faster cancels help makers pull inside the 150 ms hold, so the net effect on a taker is open.
- **Order of re-tests:** R-D3 BTC 8 bp, R-D3 BTC 4 bp, Lighter × Polymarket arb, R3T holdout read, PF1, lead-lag taker, R-D2, M2 tail, F7i, join-maker, one-touch MM. Calibration deaths are listed separately there.
