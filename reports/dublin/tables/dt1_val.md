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
