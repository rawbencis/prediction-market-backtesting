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
