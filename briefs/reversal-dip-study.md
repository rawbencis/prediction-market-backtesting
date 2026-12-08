# Reversal dip: cheap bid on the reversal side after a run of equal closes (2026-11-21)

**Verdict (2026-11-21): closed on Polymarket BTC 5m and on Lighter BTC/ETH 15m.**
- **Polymarket, June–July (17,343 windows):** a cheap bid on the reversal side after a run of 3+ loses 2.8–3.5¢ per filled share (z −3.2 to −3.9) at every price from 20¢ to 45¢, worse than both controls; longer runs are worse.
- **Polymarket, November week (1,910 windows):** read about −1.5¢ and "better than the controls"; that was a week when runs broke unusually often.
- **Lighter 15m (922 windows per asset):** every cheap resting bid loses 6–9¢ per filled share (z −3 to −4.6), with or without a run. Less competition makes it worse, not better.
- "Bet again until it wins" loses under flat and recovery sizing alike. Not automated.
- Follow-up opened by the mirror image of these tables: buying the side WITH the run once its price confirms (`candle_count.py confirm`, `3218d3a`); result pending.

Code: `candle_count.py dip` (`ab618e8`; `d755016` adds `--asset`, `--tf`, `--lighter`), branch `research/shadow-trades`.

## The operator's system (traded by hand on the F7i wallet on 11-20, which halted the bot)
- After several BTC 5m candles close the same way, rest a cheap bid on the reversal side.
- Not filled: wait. Filled against the move: the price was low enough to pay for it.
- If the bet loses, bet the same side again, sized so the eventual win pays for the losses.

## Test
- A bid at P on the chosen side, placed 2 s after the open (skipped if the ask is already ≤ P), resting to 30 s before the close, held to settlement. Maker: no fee, no rebate.
- Polymarket fill models: **strict** = the ask reached P (certain fill); **loose** = the best bid fell below P. A synthetic fair market reads about −2¢/share strict.
- Lighter fill models (few, mostly post-only makers, so quotes are not fills): recorded taker trades only. strict = a taker traded through P; loose = at P or through. A synthetic fair market reads about −3¢.

## Polymarket BTC 5m: edge = wins − P, ¢ per filled share ± 1 SE, strict

**June–July 2026 book cache (17,343 windows)**

| P | Run of 3+, against it | No signal (run of 1–2) | Run of 3+, WITH it (placebo) | Run of 5+, against | Last 5 were 4-1/5-0, against |
|---|---|---|---|---|---|
| 20¢ | **−2.76 ± 0.84** (2,030 fills) | −1.32 ± 0.47 | −1.08 ± 0.81 | −4.76 ± 1.66 | −3.17 ± 0.67 |
| 25¢ | −2.83 ± 0.87 | −1.44 ± 0.49 | −0.87 ± 0.84 | −5.43 ± 1.76 | −3.41 ± 0.70 |
| 30¢ | −2.89 ± 0.89 | −1.27 ± 0.50 | −1.00 ± 0.85 | −4.77 ± 1.84 | −3.44 ± 0.72 |
| 35¢ | −2.91 ± 0.89 (2,724 fills) | −1.44 ± 0.50 | −1.91 ± 0.86 | −3.79 ± 1.87 | −3.45 ± 0.72 |
| 40¢ | −3.06 ± 0.89 | −1.96 ± 0.49 | −2.04 ± 0.87 | −4.34 ± 1.89 | −3.39 ± 0.72 |
| 45¢ | −3.46 ± 0.89 | −2.67 ± 0.50 | −2.54 ± 0.95 | −3.70 ± 1.89 | −3.88 ± 0.72 |

- Loose fills: −1.95 to −3.16 for the run of 3+. Same sign everywhere.
- The reversal side after a run is **worse** than both controls by about 1–2¢. Reading: the market prices the reversal richer than it is worth (opening lean ~2¢ against an outcome effect of ~1.4, `candle-count-study.md`).
- Mirror image: when the reversal side's bid is filled at P, the side with the run stands at 1 − P. After a run of 3+ the with-the-run side wins 63.1 / 72.9 / 82.8% when its bid first reaches 60 / 70 / 80¢ (reversal side: 62.0 / 71.0 / 81.1%); after 5+: 64.3 / 74.8 / 84.8%. Tested directly by `confirm`.
- Any window, any side: −1.65 (20¢) to −2.86 (45¢), about the fair-market baseline; no sign that cheaper prices are worse. This study gives no support to the `bid40` premise (joined bids; its evidence is in `fee-change-nov-2026.md`).

**Dublin recordings 2026-11-14 → 11-20 (1,910 windows)**: run of 3+ against: −0.31 / −2.48 / −2.04 / −2.50 / +0.22 / −1.85 (± 2.5–3.2); controls −1.9 to −4.5 (no signal) and −4.5 to −8.1 (with the run). The run broke ~55% of the time after 3+ that week (long-run 51.2%).

**Bet again until it wins** (run of 3+, strict; P&L per $ staked, flat / recovery sizing with a stop after 4 losing fills):

| P | June–July (2,122 sequences) | Unrecovered sequences | November week (257 sequences) |
|---|---|---|---|
| 20¢ | −13.8¢ / −12.9¢ | 800 | −1.6¢ / −1.5¢ |
| 25¢ | −11.3¢ / −10.4¢ | 750 | −9.9¢ / −8.3¢ |
| 30¢ | −9.7¢ / −9.5¢ | 687 | −6.8¢ / −7.5¢ |
| 35¢ | −8.3¢ / −7.1¢ | 593 | −7.1¢ / −4.5¢ |
| 40¢ | −7.6¢ / −7.1¢ | 493 | +0.6¢ / −3.0¢ |
| 45¢ | −7.7¢ / −7.6¢ | 398 | −4.1¢ / −7.9¢ |

## Lighter BTC and ETH 15m (2026-11-11 → 11-20, 922 windows each; strict, ¢ per filled share)

| P | BTC any window | BTC run of 3+, against | BTC run of 3+, with | ETH any window | ETH run of 3+, against | ETH run of 3+, with |
|---|---|---|---|---|---|---|
| 20¢ | −5.94 ± 1.96 | −8.57 ± 3.80 | −10.79 ± 3.32 | −6.01 ± 2.23 | −0.77 ± 5.47 | −5.42 ± 5.09 |
| 25¢ | −6.44 ± 1.97 | −11.08 ± 3.90 | −9.78 ± 3.74 | −5.86 ± 2.19 | −1.81 ± 5.08 | −7.54 ± 4.78 |
| 30¢ | −8.02 ± 1.92 | −12.29 ± 3.90 | −10.37 ± 3.84 | −8.12 ± 2.09 | −3.86 ± 4.68 | −7.53 ± 4.42 |
| 35¢ | −8.88 ± 1.94 | −11.36 ± 4.05 | −12.87 ± 3.76 | −7.96 ± 2.06 | −6.70 ± 4.38 | −11.47 ± 4.20 |
| 40¢ | −8.56 ± 1.96 | −7.72 ± 4.15 | −13.48 ± 3.84 | −9.17 ± 2.05 | −8.10 ± 4.33 | −12.97 ± 4.22 |
| 45¢ | −8.26 ± 2.01 | −6.76 ± 4.17 | −13.61 ± 3.96 | −9.03 ± 2.08 | −6.60 ± 4.35 | −10.55 ± 4.36 |

- Every row is negative; the "any window" rows are 3–4.6 standard errors below zero on 240–580 fills, and 3–6¢ below the fair-market baseline. A run adds nothing readable (70–136 fills per cell).
- Fill rates 25–67%; unfilled bids' side won only 57–88% of the time (99% on Polymarket), i.e. many winners trade through without a taker sell reaching the bid: flow is thin.
- Bet-again: −4 to −44¢ per $ staked.
- Consistent with `lighter-flip-maker.md` (never-cancelled bids lost 2–13¢ within 5 s) and `lighter-binary-options.md` (hedged maker fails; the takers are professionals).
- The other side of these fills is the Lighter taker who sells into such bids. That is the stale-quote race already examined in `lighter-binary-options.md` (S5), not a new idea.

## Reading against the pre-set rule
- Bar: strict edge ≥ +2¢ with z ≥ 2 for a run of 3+ or the last-5 rule, loose agreeing, neighbours agreeing, beating both controls. **Failed everywhere; firmly negative in the large Polymarket sample and on Lighter.**
- Lesson for sample size: the November week alone suggested the reversal side was 2–5¢ better than the controls. With nine times the data the difference has the opposite sign.

## Sizing facts kept for reference
- Sizing can't create edge (`martingale-both-sides.md`). Recovery sizing at a cheap price multiplies by 1 + P/(1 − P) per step: 1.33× at 25¢, 1.54× at 35¢, 1.82× at 45¢.
- The win pays only if the bid is filled in the winning window, where cheap bids fill least.

## Run
```
cd ~/cc && git -C ~/lighter-flips fetch -q origin research/shadow-trades
for f in candle_count.py same_token_wf2.py; do git -C ~/lighter-flips show FETCH_HEAD:$f > $f; done
# Tokyo: June-July cache
nice -n 19 python3 candle_count.py dip --outcomes ~/stwf2-cache/settlements.csv --cache ~/stwf2-cache
nice -n 19 python3 candle_count.py confirm --outcomes ~/stwf2-cache/settlements.csv --cache ~/stwf2-cache
# Tokyo: Lighter 15m
nice -n 19 python3 candle_count.py fetch --asset btc --tf 15 --start 2026-11-10 --end 2026-11-21 --out ~/cc/outcomes-btc-15m.csv
nice -n 19 python3 candle_count.py dip --asset btc --tf 15 --outcomes ~/cc/outcomes-btc-15m.csv --lighter ~/lighter-data
# Dublin recorder
systemd-run --user --scope -q -p MemoryMax=800M nice -n 19 ~/shadow-venv/bin/python candle_count.py dip --outcomes ~/cc/outcomes.csv --rec ~/shadow-rec
```
