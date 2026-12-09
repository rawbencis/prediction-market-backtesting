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
