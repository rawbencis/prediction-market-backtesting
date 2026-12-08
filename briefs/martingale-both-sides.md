# Martingale on both sides of the book (BTC 5m up/down): results and frozen rules

**Verdict (2026-11-13, real data, 17,304 markets, 45 dev / 13 holdout days): QUEUE-ONLY.**
- **Martingale sizing adds nothing.** Under every realistic fill model, every depth, price bucket, scaling model and sequencing rule loses. 0 of ~10k configs per fill model have a dev CI above 0 (through / touch / level).
- **The only passes are under the queue-front upper bound, and neither is really a martingale:**
  - **F1/queue:** a flat 5-share bid joined at the best bid at 60 s. Gross ≈ 0; the edge is the rebate. About $6–10/day.
  - **F2/queue:** pair-cost targeting. +1.2 to +1.6¢/$ under queue-front fills, but the same strategy under `touch` fills loses −6.7¢/$ (about −$5k/day). The result depends entirely on queue position.
- **Next step under the frozen rule:** a live fill test (real tiny orders, measured queue position and markout), not more backtests.
- Code: `rawbencis/prediction-market-backtesting`, branch `research/martingale-pair` (commit `4318ce3`), run in `~/martingale-pair`. Output in `~/mgp-out`, `~/mgp-report.txt`.

## Results
### Markout atlas (flat 1-share rung, s = 5 s, cancel 300 s, dev; milli/share gross, se 2–4 on large cells)
| Fill model | Rung 0 at 40–60¢ | Deep rungs 6–11 at 20–40¢ | Deep rungs 6–11 under 20¢ |
|---|---|---|---|
| through | −43 | −37 / −38 | −27 (step 3¢) |
| touch | −31 | −28 / −29 | −19 |
| level | −28 | −21 / −23 | −13 |
| queue (upper bound) | **+0.2** | −12 / −14 | −5 |
- Deeper rungs (martingale territory) are no better than the touch under realistic fills, and **worse** under the queue bound. Being filled deep below the start price is adverse selection, not a discount.
- The rebate adds about 3.5 milli/share at 50¢. It turns the queue-front rung-0 cell slightly positive and nothing else.

### Families (best = highest dev t-stat incl. rebates)
| Family / model | Configs | Dev CI > 0 | Median dev ¢/$ | Best dev ¢/$ (CI) | Best holdout ¢/$ (CI) | Walk-forward ¢/$ (CI) | Verdict |
|---|---|---|---|---|---|---|---|
| F1 / through | 9,964 | 0 | −12.1 | +0.9 [−8.0, 10.2] | +5.1 [−14.3, 22.6] | +0.4 [−9.7, 10.5] | FAIL |
| F1 / touch | 9,968 | 0 | −8.7 | +4.7 [−3.9, 14.1] | +8.3 [−11.7, 26.9] | +2.2 [−8.4, 12.9] | FAIL |
| F1 / level | 9,968 | 0 | −7.5 | +8.6 [−0.4, 18.0] | +13.4 [−9.4, 34.1] | +0.3 [−4.4, 5.5] | FAIL |
| F1 / queue | 9,972 | 536 | −2.9 | +0.74 [0.63, 0.85] | +0.48 [0.25, 0.69] | +0.73 [0.61, 0.87] | PASS (bound) |
| F2 / touch | 64 | 0 | −6.2 | −6.7 [−7.5, −5.9] | −5.3 [−7.3, −3.4] | −5.9 [−6.6, −5.1] | FAIL |
| F2 / queue | 64 | 46 | +1.1 | +1.55 [1.32, 1.78] | +1.20 [0.62, 1.76] | +1.13 [0.86, 1.40] | PASS (bound) |
| F3 / taker (zone recovery) | 288 | 0 | −2.2 | −0.3 [−1.1, 0.5] | −2.0 [−4.0, 0.5] | −3.4 [−6.7, −1.0] | FAIL |

- **F1 dev-best for through/touch/level** (s 60, step 5¢, cancel 120 s, Fibonacci K 12, pmax 30¢): positive point estimates in dev and holdout, but every CI spans 0 and the worst market is −$323. It's the noisiest corner of the grid (big deep rungs on collapsing tokens), not an edge.
- **F1/queue best:** `s60 st10 c300 flat K1 pmax990`, a single 5-share bid joined at the touch. $467 over 45 dev days ($10/day), $81 over 13 holdout days ($6/day).
- **F2/queue best:** `tgt1000 e500 mart2.0 stop285` (≤ 500 shares per side). $1.9k/day dev, $1.4k/day holdout, about $124k/day maker volume, worst market −$265. Its `touch` twin loses about $5k/day. The truth lies between the two and depends on queue position.
  - +1.2 to +1.6¢/$ is in line with what the profitable queue-priority wallets earn (+1.5¢/$ at pair cost ~0.96, two-sided wallet study). The edge exists for whoever is first in the queue.
- **Zone recovery:** loses in holdout and walk-forward. One config needed $962k of capital in a single market.
- **Cross-market sequencing (F4):** lag-1 PnL autocorrelation is 0.000–0.005 for every base. Martingale / d'Alembert only scale variance (max drawdown up to $270k on F1 bases).
- **Volume cost (airdrop track):** realistic F1 configs lose a median of 7–12¢ per $ of maker volume. The cheap-volume rows (≤ 0.25¢/$) are the same noisy deep-rung configs, with CIs spanning 0. Under queue-front fills, volume is roughly free (+0.5 to +1.5¢/$).

### Side finding (not part of the frozen test)
- P(outcome = previous outcome) = **0.485** over 17.3k consecutive markets (z ≈ −3.9): slight sign reversal between consecutive 5m windows.
- Fills on the side that lost the previous market lose about 8 milli/share less than on the side that won it, in every fill model. Both are still negative.
- This is a single statistic, found after the fact. Untested: whether the opening book already prices it, and whether it holds in the holdout. It's too small to beat the taker fee at 50¢ (1.75¢).

## Question
Can any scaling, sizing or sequencing of maker bids on BOTH tokens (UP and DOWN) earn a slim but solid edge, including the 20% maker rebate? If not, how much maker volume can be bought, and at what cost per $, for POLY airdrop eligibility?

## Prior (why this is hard)
- Settlement PnL is linear in fills: sum over fills of qty × (win − price). A staking rule (martingale, averaging down, pair-cost targeting) only changes **which fills get weight**. It can't create EV. It only helps if fills in some observable state have positive markout to settlement.
- Earlier studies measured maker markouts of −3 to −6¢/share (flips, pair maker, two-sided quoter v1/v2). The rebate is ≤ 0.35¢/share at 50¢.
- So the sweep is really a map of markout by state (depth below the anchor, price, time, fill model). The staking families sit on top of it.

## Data
`/home/ubuntu/stwf2-cache`: 2026-06-01..07-31, 17,304 BTC 5m markets, top-of-book npz plus `settlements.csv`. Dev = before 2026-07-19, excluding 06-01..03 (desync burst). Holdout = 07-19 onwards. Latency 250 ms, base size 5 shares.

## Families (about 36k configs)
- **F1 static two-sided ladders:** rung j at bid(s) − j·step on both tokens.
  - Start s ∈ {5, 30, 60, 120, 200, 240} s; step ∈ {1, 2, 3, 5}¢; cancel ∈ {120, 240, 300} s.
  - K ∈ {1, 2, 3, 5, 8, 12} rungs; only rungs ≤ pmax ∈ {99, 50, 30}¢.
  - 10 scaling models: flat, geo0.5 (anti-martingale), linear, geo 1.25/1.5/2/3, Fibonacci, equal-dollar, and **recover** (each rung sized so that side winning recovers all cost on that side plus the base profit).
  - Rung size capped at 20k shares and by visible liquidity.
- **F2 dynamic pair-cost martingale (gabagool-style):** re-quote both bids every 5 s.
  - Price capped so that avg_other + px ≤ target ∈ {0.95, 0.97, 0.99, 1.00}; first leg ≤ 50 / 45¢.
  - Size: mart ×1.5 / ×2 per fill on that side, or bal ×1 / ×2 (rebalance toward the other side; average down only ≥ 1¢ below own average).
  - Stop adding at 240 / 285 s; ≤ 500 shares per side.
- **F3 zone recovery (taker hedge martingale):** after each zone break (z ∈ {5, 10, 15, 20}¢), buy the other side, sized so the newest side winning nets ≥ target.
  - Up to n ∈ {3, 5, 8} legs; start s ∈ {5, 60, 150} s; start side UP or DOWN.
  - With and without a cap at displayed ask size. Taker fee charged.
- **F4 cross-market sequencing:** martingale (r 2/3, L 4/6), anti-martingale and d'Alembert on the per-market PnL of each family's best config.

## Fill models (nested; each is a superset of the one before)
| Model | Filled when | Size cap |
|---|---|---|
| through | ask < px | max ask size while crossed |
| touch | ask ≤ px | same |
| level | best bid drops below px (level consumed **or pulled**) | displayed size at px |
| queue | level + every best-bid size decrement while bid = px | upper bound on queue-front fills |

`through` and `touch` are the realistic quote proxy. `level` is optimistic. `queue` assumes we are first in the queue and that every size reduction (including cancels) was a trade against us.

## Frozen pass rules (set before real data)
- **Family × model PASS** = the dev-picked config has a holdout CI lower bound > 0 (incl. rebates) **and** ≥ $2/day at base size, **and** walk-forward OOS CI lower bound > 0.
- **Overall:**
  - PASS if any through / touch / level / taker cell passes → build a live maker shadow for that family.
  - QUEUE-ONLY if only `queue` cells pass → the edge needs queue priority; only a live fill test can tell.
  - FAIL otherwise → stop martingale / both-sides staking on Polymarket 5m.
- **Airdrop track:** no pass rule. The cost table is the input to that decision.

## Synthetic validation (`test_martingale_pair.py`, 5 tests pass locally and on EC2)
- Fill models are nested. A flat book gives no fills. Recover sizes meet their target. Zone recovery: the last side winning is always > 0.
- **Calibrated book + 300 ms stale quotes:** through/touch/level FAIL; verdict QUEUE-ONLY.
- **Planted overreaction (book = Φ(2z)):** every maker family PASSes; zone recovery loses.
- A small sample plus a 36k-config grid produces false winners (a 330-market run gave a dev-best CI of [+6, +18]¢/$, then −14¢/$ in holdout). That is why the holdout and walk-forward gates are required.

## Run (EC2)
```
git clone -b research/martingale-pair https://github.com/rawbencis/prediction-market-backtesting ~/martingale-pair
cd ~/martingale-pair && python3 -m unittest test_martingale_pair -v
nohup python3 martingale_pair.py scan --cache /home/ubuntu/stwf2-cache --out ~/mgp-out --workers $(nproc) > ~/mgp-scan.log 2>&1 &
python3 martingale_pair.py report --out ~/mgp-out | tee ~/mgp-report.txt
```
- The report's `vol_k_usd` field is actually in **$**, not k$ (label bug; values are correct).

## Limits
- Quote-proxy fills: no trade prints and no queue position. `queue` is a bound, not a fill simulator; cancels counted as fills make it optimistic.
- One 61-day regime (Jun–Jul 2026), 5m BTC only; 15m and other assets are not covered.
- The rebate is the pool share expected if all maker fills are against fee-paying takers.
