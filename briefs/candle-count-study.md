# Candle count: do earlier BTC 5m outcomes predict the next window? (2026-11-18)

**Verdict (2026-11-18): closed as a signal. The outcome effect is real-looking (+1.36 ± 0.37 points when 4 or 5 of the last 5 windows closed the same way), but the opening book already leans toward that side by more than that (+2.2¢ ± 0.6¢ one second after the open, November recordings). No bot change: the live variants quote off the market's best bid, so the lean is already in our prices; adding it again would double count.**

Code: `candle_count.py`, branch `research/shadow-trades`, latest `bb5dda8`.

## Question (operator, 2026-11-18)
Count how often recent 5m candles closed up or down over a rolling period and shade our bids accordingly; lean further the longer a streak runs. Target: ≥ 1¢/share.

## Outcomes (Gamma winners, 2026-06-01 → 11-17, 48,926 windows; 1 point = 1¢/share at a fair fill)
**Bet against the majority of the last N windows** (points ± SE):

| N | All | June–July | August onward |
|---|---|---|---|
| 1 | +0.40 ± 0.23 | +1.35 ± 0.38 | **−0.13 ± 0.28** |
| 3 | +0.68 ± 0.23 | +0.74 ± 0.38 | +0.64 ± 0.28 |
| 5 | **+0.96 ± 0.23** (z 4.2) | +0.64 ± 0.38 | +1.14 ± 0.28 |
| 10 | +0.85 ± 0.26 | +0.70 ± 0.44 | +0.93 ± 0.33 |
| 20 | +0.91 ± 0.25 | +0.97 ± 0.42 | +0.88 ± 0.31 |
| 50 | +0.72 ± 0.24 | +0.66 ± 0.40 | +0.75 ± 0.30 |
| 100 | +0.65 ± 0.24 | +0.50 ± 0.40 | +0.73 ± 0.30 |
| 288 | +0.06 ± 0.24 | −0.10 ± 0.40 | +0.14 ± 0.29 |

**Dose-response** (all data; August onward after the semicolon):

| N | Mild majority | Clear | Strong | Extreme |
|---|---|---|---|---|
| 3 | 2-1: +0.52 ± 0.26; +0.52 | | | 3-0: +1.18 ± 0.46; +1.01 |
| 5 | 3-2: +0.73 ± 0.28; +1.00 | | 4-1: +1.31 ± 0.41; +1.45 | 5-0: +1.63 ± 0.94; +1.04 |
| 10 | 6-4: +0.49 ± 0.35; +0.64 | 7-3: +1.13 ± 0.48; +0.91 | 8-2: +1.90 ± 0.80; +3.26 | 9-1+: +0.90 ± 1.68; −2.33 |
| 20 | 11–12: +0.55 ± 0.30; +0.36 | 13–15: +1.78 ± 0.48; +2.21 | 16–17: +2.50 ± 2.50 | |
| 50 | 26–31: +0.68 ± 0.25; +0.69 | 32–37: +1.54 ± 1.11; +1.83 | | |

- Pooled: 4 or 5 of the last 5 the same → +1.36 ± 0.37 on 36% of windows; 13+ of the last 20 → +1.81 ± 0.47 on 29%.
- Streaks (next is the same, points vs 50%): L1 −0.12 ± 0.32 · L2 −0.21 ± 0.45 · L3 −1.14 ± 0.64 · L4 −0.84 ± 0.91 · L5 −2.35 ± 1.30 · L6 +0.93 ± 1.89 · L7+ −2.73 ± 1.92. Pooled L ≥ 3: −1.18 ± 0.46.
- Walk-forward (each day the cell that won most over the previous 30 days): 37,359 bets, +0.75 ± 0.26, day-resampled 90% (+0.37, +1.12).
- The pre-specified one-candle reversal (48.5% in June–July, `martingale-both-sides.md`) fails out of sample. The rolling rule passes the walk-forward bar and the dose-response holds in both periods. ~42 cells looked at.

## Rule frozen before any price data
When 4 or 5 of the last 5 windows closed the same way, favour the opposite side in the next window.

## Is it priced? Dublin recordings 2026-11-14 → 11-17 (1,039 BTC 5m windows)
Mid of the side each rule would buy (0.5000 = no lean):

| Rule | n | 1 s after open | 5 s | 30 s |
|---|---|---|---|---|
| against the previous window | 1,039 | 0.5017 ± 0.0033 | 0.5015 | 0.5026 |
| against majority of last 3 | 1,039 | 0.5039 ± 0.0033 | 0.5008 | 0.5030 |
| against majority of last 5 | 1,039 | 0.5089 ± 0.0033 | 0.5087 | 0.5116 |
| **last 5 was 4-1 or 5-0 (frozen rule)** | 376 | **0.5217 ± 0.0056** | 0.5144 ± 0.0061 | 0.5171 ± 0.0086 |
| against majority of last 20 | 868 | 0.5097 ± 0.0035 | 0.5087 | 0.5080 |
| last 20 was 13-7 or more | 268 | 0.5118 ± 0.0061 | 0.5108 | 0.5071 |
| against majority of last 50 | 935 | 0.5014 ± 0.0035 | 0.5004 | 0.5048 |
| against a streak of 3 or more (5 s) | 254 | | 0.5212 ± 0.0072 | |

- The lean sits where the outcome effect is (N = 5, 20; streaks ≥ 3) and not where it isn't (N = 1, 3, 50). For the frozen rule it is +2.2¢ ± 0.6¢ at 1 s (z 3.9), against an outcome effect of +1.36 ± 0.37. Priced, possibly over-priced (difference −0.8 ± 0.7, not significant).
- Method note: the mid just after the open varies by ~11¢ from window to window even at 1 s, so the lean's precision is ±0.6¢ on 376 windows, not the ±0.1¢ first assumed. Why the opening mid is that dispersed is not understood (wide or one-sided opening books are the likely cause).
- Not run: the June–July cache on Tokyo (would show whether the market priced it back then too). Low priority now.

## Why no bot change
`bid` joins the market's best bid and `f7i` bids one tick above it, on each side. When the book leans 2¢ toward one side, our bid there is already 2¢ higher. A separate count adjustment would add the lean twice. The live losses come from which fills we get (1 s markout −0.3¢ for `bid`, −1.2¢ for `vol`), not from the level of our prices.

## Run
```
cd ~/cc && git -C ~/lighter-flips fetch -q origin research/shadow-trades
for f in candle_count.py same_token_wf2.py; do git -C ~/lighter-flips show origin/research/shadow-trades:$f > $f; done
systemd-run --user --scope -q -p MemoryMax=800M nice -n 19 ~/shadow-venv/bin/python candle_count.py eval --outcomes ~/cc/outcomes.csv --rec ~/shadow-rec
```
