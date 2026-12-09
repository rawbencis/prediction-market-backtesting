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
