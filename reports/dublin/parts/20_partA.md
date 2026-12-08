## 2. Part A: can anything be deployed on Lighter?

**Answer: no.** Binaries: no, and nothing new to test from Dublin. Perps: no on the two ideas tested tonight; three perp ideas need Tokyo data and have low priors.

Lighter facts used (docs.lighter.xyz, fetched 12-08; API `orderBooks` checked from this box): standard account 0 maker / 0 taker fee with **300 ms taker latency and 300 ms cancel latency**; premium account taker 2.8 bp, maker 0.4 bp, taker latency 140 ms, cancels and post-only with no added latency. Hyperliquid base tier: taker 4.5 bp, maker 1.5 bp. Lighter binaries: 0.01·p(1−p).

@@table partA_lighter

**The numbers that decide it**
- **Binaries:** LR3 upper bound −3.89¢/share with no latency and no competition (K1, Tokyo 12-03); L1 maker holdout −1.96¢ with 0 ms cancels; TL1 0 of 1,020 cells; CS1 +0.65¢ [−0.95, +2.36]. Nothing clears +1¢.
- **Perps, burst continuation (D2P, dev 11-14..29, Binance USD-M as the price proxy, entry 1 s after the signal):** best cell with ≥ 150 signals: BTC 8 bp, 5 s hold, +0.49 bp gross [+0.20, +0.77]. Cost: about 2 bp on a Lighter standard account (spread only), 5.6 bp + spread on premium, 10 bp on Hyperliquid. 0 of 24 cells. Validation not opened.

@@table d2p_dev

- **Perps, funding carry (D3F, dev 2026-08-01..10-31, hourly funding from the three venues' public APIs):** mean funding was Lighter +5.6 to +7.9% a year, Hyperliquid +7.6 to +8.6%, Binance +4.0 to +5.9%. The differentials flip sign too often to harvest: the best cell that is in position ≥ 30 days nets +0.5% a year on gross notional (BTC, Lighter vs Binance, 168 h look-back). 0 of 24 cells. Validation not opened.

@@table d3f_dev

**Tokyo briefs:** none written. Rows 5, 6, 8 and 14 need Lighter perp books and trades at millisecond resolution, which `~/lighter-data` does not hold (it records the binaries), so each would start with a new recorder rather than a test; given a 300 ms (standard) or 140 ms (premium) taker hold against 0 ms maker cancels, I rate all three below the 12-14 re-tests and did not spend a brief on them. HP1 and TL1H already have frozen plans on Tokyo.
