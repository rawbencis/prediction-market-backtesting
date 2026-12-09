# Two-sided wallets: do they make money, and from what?

**Verdict (2026-11-13):**
- **Wallets:** formally passes (`pass_build_mm_shadow`), but on only about 4 days (391 markets), so the CI is not credible. The profit sits in a handful of maker wallets that buy pairs at ~0.96.
- **Our quoter, both versions: fails on dev.** v1 (Polymarket mid): all 96 configs lose, markout −3 to −4¢/share. v2 (Binance-gated requotes): best config at 300 ms is −1.27¢/$ with markout −2.85¢/share.
- **The stated kill rule is hit** (best markout worse than −1¢/share): stop developing a two-sided quoter on Polymarket. The registered 2026-11-21 reads still run as a formality.

## Question
In the poly-smart-flow data, about a third of wallet × market rows hold both UP and DOWN, concentrated in about 200 wallets. Is that a profitable market-making pattern worth building (two-sided maker on up/down), or just inventory and hedging that doesn't pay?

## Wallet results (development split, run 2026-11-13 on backup `…20261113T113153…`)
- **Scope:** 391 BTC 15m markets (about 4 days before 2026-10-23), 108,337 wallet-markets. 5,655 wallet-markets exited before minute 10 and are excluded. No missing economics. The provider PnL identity holds (p99 error 0.0001).
- **Fees:** all wallets paid $70.6k, so the rebate pool is at most $14.1k over the period.

| Cohort | Wallets | Notional $ | Net $ | Net ¢/$ (90% CI) | Pair | Dir | Fee | Pair cost (median) | Taker | Wallets > 0 |
|---|---|---|---|---|---|---|---|---|---|---|
| Directional | 602 | 539k | −21.9k | −4.07 [−8.32, +1.85] | 0.00 | −2.52 | −2.02 | 1.061 | 0.84 | 38% |
| Mixed | 321 | 2.08M | +10.9k | +0.52 [−1.64, +3.05] | +0.08 | +1.81 | −1.43 | 1.011 | 0.55 | 48% |
| **Inventory** | 141 | 5.85M | +61.5k | **+1.05 [+0.78, +1.23]** | +0.66 | +0.63 | −0.31 | 1.000 | 0.10 | 52% |
| Top 200 | 200 | 6.71M | +97.6k | +1.46 [+0.87, +2.06] | +0.50 | +1.23 | −0.37 | 1.000 | 0.12 | 56% |
| Ineligible (< 20 markets) | 2,665 | 483k | −110.2k | −22.8 [−29.2, −16.4] | −0.19 | −20.2 | −2.49 | 1.000 | 0.82 | 38% |
| All | 3,729 | 8.95M | −59.7k | −0.67 [−0.85, −0.44] | +0.44 | −0.41 | −0.79 | 1.000 | 0.26 | 39% |

(Pair, Dir and Fee are ¢ per $ of notional.)

- **Who pays:** small, one-off wallets lose 22.8¢/$ (−$110k), mostly on direction and as takers. Two-sided wallets as a group collect it.
- **Inside the inventory cohort, four types:**
  - **Split/mint inventory** (four wallets with $430–440k notional each, all 391 markets): pair cost exactly 1.000, pair lock 0, taker 0, net ≈ 0.
  - **Profitable makers:** `0xcfdd…` (pair cost 0.962, pair +$5.1k, dir −$1.1k, taker 0.12, +1.56¢/$), `0xb945…` (0.966, +$3.5k / −$1.0k, taker 0.05, +1.48¢/$), `0x7e5d…` (0.956, +$1.9k / +$1.6k, +3.58¢/$).
  - **Break-even makers:** look-alike wallets, $70–140k each (e.g. `0x6ed5…`, `0x5076…`, `0x8421…`, `0x7b32…`): pair +$700, direction −$1.4k to −$1.9k, net slightly negative.
  - **Directional takers who hedge** (`0xb55f…`, `0x21f4…`, `0x5e60…`, `0xce25…`): pair cost > 1, profit from direction, taker 0.3–0.85.

### Caveats
- About 4 day clusters (CI optimistic).
- Minute-10 truncation.
- Early exits excluded; rebates excluded.
- Notional diluted by split-only wallets.

## Paper quoter v1 (Polymarket mid): development result
- **Data:** 208 of 391 dev markets have book data (about 3 days; the recorder started about 2026-10-20).
- **Result:** all 96 configs lose. At 300 ms −2.6 to −17.3¢/$; 5 s markout −3.0 to −4.3¢/share in every config, whatever the discount (1–5¢); 150 vs 300 ms barely differs.
- **Registered pick:** h 2¢, R 5 s, k 0.02, S 120 s: −2.58¢/$, CI [−4.85, +0.68], markout −3.08¢.

## Paper quoter v2: Binance-gated (`two-sided-quoter-bn-v1`, commit `fba9bc3`): development result
- **Data:** the same 208 markets with Binance USD-M aggTrades (0.8–1.2M trades/day, 2026-10-18..23).
- **Best at 300 ms (registered pick):** ref pm, trigger 2 bp, h 2¢, R 5 s: −$87 over 3 days, **−1.27¢/$, CI [−1.90, +0.09]**, markout **−2.85¢/share**, pair cost 1.002, 11 requotes per market.
- **Range at 300 ms:** −1.3 to −12.6¢/$; markout −2.3 to −3.4¢/share in all 36 configs. No config has a CI above 0.
- **At 150 ms:** one of 36 configs is positive (pm, 2 bp, 2¢, 5 s: +0.39¢/$, CI [−0.93, +2.66], $8.9/day). One positive cell out of 36 is about what chance gives, and it isn't the judged latency.
- **The Binance fair (bn) buys pairs much cheaper but loses more on direction.** Pair cost reaches 0.87–0.93 (pair lock +$250–350), but the leftover inventory loses $500–770, so net is worse than pm. The model fair and the Polymarket book disagree, and the book wins.
- **v1 → v2:** the best loss roughly halves (−2.58 → −1.27¢/$), but markout barely moves (−3.08 → −2.85¢). Requoting on BTC moves removes some pick-offs; what remains is adverse selection that a 1–4 bp Binance trigger doesn't see.
- **Why our replay can't reproduce the profitable makers:** fills only come from prints that trade *through* our bid, or *at* it when we improved the best bid. A maker sitting early in the queue at a static level is filled by uninformed flow *at* its price, and that edge (pair cost ~0.96 from queue priority) can't be measured from prints without queue data. What the replay does show: re-pricing faster on Binance does not turn the fills we can measure into profit.

## Decision
- **Kill rule hit** (stated before the run): best dev markout −2.85¢/share, worse than −1¢. Stop developing a two-sided Polymarket quoter.
- **Still read on 2026-11-21 (cheap, registered):** A (inventory cohort on the window), B (dev makers frozen by mechanism), C (v1 pick) and the v2 pick (pm, 2 bp, 2¢, 5 s). If B confirms the makers keep earning while our quoters fail, the edge is queue priority and speed we don't have, not a strategy we can copy.

## Registered confirmation (`two-sided-confirm-v1`, commit `5fd7890`)
**Window:** markets starting 2026-11-10 to 2026-11-21 (after the cohort-gate v2 window, which stays untouched). All evaluators refuse to read window labels before 2026-11-21 01:00 UTC.
- **A.** The window's own inventory cohort must pass the same three conditions.
- **B.** Dev makers (inventory, ≥ 100 markets, median pair cost < 0.98, taker < 0.2) confirmed if window net ¢/$ CI lower bound > 0.
- **C / v2.** Each dev pick judged at 300 ms: CI lower bound > 0, markout > 0, ≥ $5/day at 10 shares, ≥ 600 markets.

## Method (wallet PnL)
- Holding at the market's last selected offset, settled on the official label.
  - pnl_net = up_q·W + down_q·(1−W) − entry costs + realized − buy fees
  - pair lock = min(up, down) · (1 − avg_up − avg_down); direction = the rest
  - taker proxy = fees paid ÷ taker-fee curve at average prices
- **Cohorts (outcome-blind):** ineligible < 20 markets; directional = never materially two-sided (min/max ≥ 0.10); inventory = ≥ 50% of markets materially two-sided; mixed otherwise.
- **Code:** `rawbencis/poly-smart-flow`, branch `research/two-sided-pnl`.
