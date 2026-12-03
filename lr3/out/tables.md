| set | signals | per day | +50 | +100 | +160 | +300 | +500 | +1000 | first reprice ms p10 / p50 / p90 |
|---|---|---|---|---|---|---|---|---|---|
| all (30-900 s left) | 27,213 | 2721 | 80% | 67% | 50% | 38% | 35% | 31% | 18 / 119 / 639 |
| maker on top (proxy): 712772 | 12,635 | 1264 | 80% | 67% | 47% | 35% | 33% | 29% | 17 / 111 / 359 |
| maker on top (proxy): 763239 | 5,606 | 561 | 77% | 62% | 48% | 37% | 34% | 31% | 17 / 111 / 904 |
| maker on top (proxy): other | 2,442 | 244 | 85% | 73% | 60% | 48% | 42% | 36% | 25 / 163 / 2301 |
| maker on top (proxy): none | 6,530 | 653 | 82% | 68% | 52% | 40% | 37% | 33% | 19 / 127 / 768 |
| spread <=2c | 2,548 | 255 | 67% | 45% | 28% | 15% | 13% | 10% | 16 / 78 / 264 |
| spread 3-4c | 7,532 | 753 | 75% | 58% | 36% | 22% | 21% | 18% | 19 / 113 / 303 |
| spread >4c | 16,871 | 1687 | 84% | 73% | 58% | 47% | 44% | 39% | 18 / 127 / 803 |
| time left 900-300 s | 24,144 | 2414 | 80% | 67% | 50% | 38% | 35% | 31% | 19 / 120 / 607 |
| time left 300-120 s | 2,628 | 263 | 78% | 65% | 49% | 38% | 34% | 32% | 13 / 104 / 803 |
| time left 120-30 s | 441 | 44 | 78% | 67% | 52% | 39% | 33% | 34% | 19 / 122 / 1566 |
| primary range (30-300 s left) | 3,069 | 307 | 78% | 65% | 50% | 38% | 34% | 33% | 14 / 107 / 867 |

Polymarket R-D3 (Dublin, BTC 5m): still hittable 91% at +100 ms, 74% at +250, 51% at +500, 29% at +1,000.

V3 favoured-side taker trades within 500 ms after a primary signal: 2,208 trades, 132,480 shares, 568 windows
  c/share to settlement net of fee: +4.39; time after seen (ms) p10/p50/p90: 131 / 279 / 432
  90% CI (bootstrap by window): -0.34 .. +8.93
  trades 0-160 ms after seen: 333, 14,814 sh, +4.26 c/sh
  trades 160-500 ms after seen: 1,875, 117,667 sh, +4.40 c/sh
  taker 281474976509656: 37,350 sh (28%), +8.44 c/sh, dt p50 276 ms
  taker 281474976468506: 15,425 sh (12%), +9.93 c/sh, dt p50 282 ms
  taker 768546: 13,268 sh (10%), +5.42 c/sh, dt p50 306 ms
  taker 281474976467463: 11,135 sh (8%), +4.23 c/sh, dt p50 262 ms
  taker 281474976433171: 6,610 sh (5%), -0.37 c/sh, dt p50 314 ms
  makers hit: 712772 97%, 281474976468907 1%, 281474976491417 1%
