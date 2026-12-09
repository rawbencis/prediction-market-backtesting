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
