ubuntu@ip-172-31-25-97:~$ git clone --depth 1 -b data/f7i-live-1118 git@github.com:rawbencis/poly-maker.git ~/f7i-live-log
Cloning into '/home/ubuntu/f7i-live-log'...
git@github.com: Permission denied (publickey).
fatal: Could not read from remote repository.

Please make sure you have the correct access rights
and the repository exists.
ubuntu@ip-172-31-25-97:~$ gh auth status && gh repo clone rawbencis/poly-maker ~/f7i-live-log -- --depth 1 -b data/f7i-live-1118
Command 'gh' not found, but can be installed with:
sudo snap install gh  # version 2.86.0-112-gc30647b78, or
sudo apt  install gh  # version 2.45.0-1ubuntu0.3
See 'snap info gh' for additional versions.
ubuntu@ip-172-31-25-97:~$ ls -la ~/reports/ | tail -6
cat ~/reports/2026-11-18-15m-makers.md
cd ~/overnight-wt && git log --format='%h %ci %s' -5 research/overnight-1117
-rw-rw-r--  1 ubuntu ubuntu 43838 Nov 17 05:07 2026-11-17-overnight.md
-rw-rw-r--  1 ubuntu ubuntu 17750 Nov 18 12:47 2026-11-18-15m-makers.md
-rw-rw-r--  1 ubuntu ubuntu 28714 Nov 18 03:54 2026-11-18-15m.md
-rw-rw-r--  1 ubuntu ubuntu 23545 Nov 18 17:38 2026-11-18-alts.md
-rw-rw-r--  1 ubuntu ubuntu 16835 Nov 18 10:04 2026-11-18-late-dump.md
-rw-rw-r--  1 ubuntu ubuntu  7287 Nov 17 22:15 2026-11-18-live-scenario.md
# BTC 15m makers: are their profits queue position or selection? — 2026-11-18

Follow-up to `2026-11-18-15m.md` §3i. Wallets: `0x239e726f1f4131ca78a7e5abf1fec86bfc151c10`, `0xe29042f5d913dcc4015aab3455c13c58514ca33f`, `0x13c62167d1c8df2b87dba8feb7abf43710e24048`. Market: BTC 15m.
- **Data:** recorded only. Selection days 11-14..16; out of sample 11-17 and **11-18 (partial: 00:00–12:40 UTC, the day was still running)**.
- **Method:** Polymarket data only, no Binance rows read. `act_rec.py fills` got a `--no-binance` flag; one memory-capped job at a time.
- **Code:** `~/overnight-wt/mk_wallets.py`, `act_rec.py`. Branch `research/overnight-1117`, local only.
- **0x13c621 has no BTC 15m fills at all on 11-14..18** (it trades BTC 5m), so it can't be studied here and is left out.

## 1. Out of sample first (settled maker P&L; maker = no fee in the census)

| wallet | days | maker fills | markets | $ volume | ¢/$ | 90% CI (market) | P&L $ | taker fills (¢/$) |
|---|---|---|---|---|---|---|---|---|
| 239e726f1f… | 11-14..16 (selection) | 3,589 | 202 | 19,566 | +3.07 | [+0.85, +5.15] | +600 | 1112 (-0.95) |
| 239e726f1f… | 11-17 OOS | 1,815 | 96 | 14,210 | +0.65 | [-2.48, +3.67] | +92 | 682 (-1.84) |
| 239e726f1f… | 11-18 OOS (00:00-12:40) | 969 | 50 | 7,640 | +1.64 | [-2.28, +5.38] | +126 | 313 (+0.74) |
| e29042f5d9… | 11-14..16 (selection) | 7,566 | 201 | 54,650 | +2.97 | [+0.97, +4.82] | +1,621 | 838 (-6.06) |
| e29042f5d9… | 11-17 OOS | 2,614 | 97 | 15,316 | +0.00 | [-3.53, +3.70] | +1 | 393 (-1.56) |
| e29042f5d9… | 11-18 OOS (00:00-12:40) | 1,496 | 50 | 7,897 | -1.41 | [-6.45, +3.03] | -112 | 242 (+7.68) |

- **e29042f5d9… is centred at zero out of sample** (11-17 +0.00¢/$, 11-18 −1.41¢/$). **Dropped from step 2**; its rows below are reference only.
- **239e726f1f… stays positive out of sample** (+0.65 and +1.64¢/$), but both CIs include 0 (≈ 1.5 days, ~150 markets).
- Both wallets' taker fills lose on most days. Their profit, where there is any, is in maker fills.

## 2. Main result: markouts of their own fills vs our simulated join-maker (¢/share; markouts only while the book is two-sided and > 30 s remain)

| maker fills (c/share, 90% CI by market) | fills | mo 1 s | mo 5 s | mo 30 s | mo 60 s | settle |
|---|---|---|---|---|---|---|
| 239e726f1f… all days 11-14..18 | 6,393 | +0.17 [+0.09, +0.24] | +0.21 [+0.02, +0.39] | +0.26 [-0.15, +0.64] | +0.30 [-0.18, +0.75] | +0.90 [+0.17, +1.65] |
| 239e726f1f… 11-14..16 | 3,589 | +0.22 [+0.14, +0.31] | +0.28 [+0.07, +0.51] | +0.19 [-0.26, +0.64] | +0.36 [-0.31, +0.97] | +1.37 [+0.38, +2.29] |
| 239e726f1f… 11-17..18 OOS | 2,804 | +0.11 [-0.02, +0.23] | +0.14 [-0.17, +0.41] | +0.32 [-0.32, +0.90] | +0.25 [-0.43, +0.93] | +0.46 [-0.66, +1.62] |
| e29042f5d9… all days 11-14..18 (dropped after step 1; reference only) | 11,697 | +0.28 [+0.14, +0.43] | +0.37 [+0.16, +0.60] | +0.25 [-0.12, +0.62] | +0.66 [+0.16, +1.20] | +0.89 [+0.14, +1.58] |
| e29042f5d9… 11-14..16 | 7,566 | +0.29 [+0.12, +0.48] | +0.22 [-0.08, +0.51] | +0.38 [-0.08, +0.85] | +1.09 [+0.45, +1.74] | +1.36 [+0.44, +2.20] |
| e29042f5d9… 11-17..18 OOS | 4,131 | +0.25 [-0.02, +0.48] | +0.73 [+0.48, +0.96] | -0.08 [-0.72, +0.54] | -0.38 [-1.17, +0.39] | -0.22 [-1.57, +1.01] |
| sim `bid` 60 s no pull, live (dev 11-14..16, strict, pess) | 4,716 | -1.10 | -1.20 | -1.40 | -1.30 | -1.39 [-1.92, -0.87] |
| sim `bid` 60 s no pull, dublin (dev 11-14..16, strict, pess) | 5,029 | -1.00 | -1.12 | -1.24 | -1.21 | -1.07 [-1.50, -0.62] |

**The real maker's fills are not adversely selected; ours are.**
- 239e726f1f's maker fills earn **+0.17¢ at 1 s [+0.09, +0.24]** and **+0.21¢ at 5 s [+0.02, +0.39]** over all days. In-sample +0.22 / +0.28¢; out of sample +0.11 / +0.14¢, CIs touching 0.
- Our sim of the same idea (join a new level, rest 60 s, behind all displayed size) gets **−1.10¢ at 1 s**, at `live` or `dublin` speed. That is a **≈ 1.3¢ gap** in the short markout alone.
- Settlement adds more on top for the wallet: **+0.90¢/share all days [+0.17, +1.65]**; in-sample +1.37, out of sample +0.46 [−0.66, +1.62].

## 3. Where it comes from (239e726f1f…, maker fills, all days; e29042f5d9… for reference)

`act_rec.py fills --asset btc --tf 15 --wallet … --summary --no-binance` (¢/$ by bucket plus the pairs summary) is in `~/overnight-wt/out/mk/fills_summary.txt`. Its pairing lines:
- **239e726f1f…:** 348 markets, both sides bought in all of them. 83% of shares paired at an average pair cost of **1.003** (pairs lose $181); **+$739 from unpaired shares**. Maker fills +1.97¢/$, taker fills −0.98¢/$.
- **e29042f5d9…:** 85% paired at **0.952** (+$4,107 locked), but **−$3,143 from unpaired shares**. Maker +1.94¢/$, taker −3.35¢/$.

The same cuts with markouts beside settlement (¢/share, share-weighted):

#### 239e726f1f… maker fills, BTC 15m, 11-14..18 (n 6,393)
| cut | bucket | fills | share of shares | settle c/share | mo 1 s | mo 5 s | mo 30 s | $ P&L |
|---|---|---|---|---|---|---|---|---|
| token price | [0.0, 0.1) | 2,627 | 0.42 | -1.48 | +0.27 | +0.21 | +0.55 | -561 |
| token price | [0.1, 0.25) | 340 | 0.04 | +0.51 | +0.04 | +0.11 | +0.50 | +19 |
| token price | [0.25, 0.4) | 189 | 0.02 | -1.24 | -0.55 | +1.53 | +3.89 | -25 |
| token price | [0.4, 0.6) | 358 | 0.05 | +0.16 | +0.18 | -0.24 | +1.27 | +7 |
| token price | [0.6, 0.75) | 509 | 0.08 | +5.42 | +0.14 | +0.63 | -0.34 | +388 |
| token price | [0.75, 0.9) | 1,197 | 0.19 | +3.33 | +0.01 | +0.05 | -0.10 | +587 |
| token price | [0.9, 1.01) | 1,173 | 0.20 | +2.21 | +0.24 | +0.19 | -0.40 | +402 |
| minutes left | [0.0, 1.0) | 1,029 | 0.14 | +2.56 | +0.50 | +1.27 | +nan | +320 |
| minutes left | [1.0, 3.0) | 1,715 | 0.29 | +1.12 | -0.03 | +0.19 | +0.87 | +294 |
| minutes left | [3.0, 5.0) | 1,313 | 0.21 | -0.19 | +0.19 | +0.21 | +0.22 | -36 |
| minutes left | [5.0, 10.0) | 1,591 | 0.25 | +1.95 | +0.24 | +0.16 | +0.01 | +446 |
| minutes left | [10.0, 15.017) | 745 | 0.12 | -1.95 | +0.18 | -0.11 | -0.00 | -206 |
| vs best bid (ticks) | [-99.0, -1.5) | 116 | 0.02 | -0.21 | +3.21 | +1.37 | +0.58 | -4 |
| vs best bid (ticks) | [-1.5, -0.5) | 180 | 0.03 | +4.59 | +1.24 | +0.59 | +1.59 | +133 |
| vs best bid (ticks) | [-0.5, 0.5) | 4,695 | 0.69 | +0.59 | +0.33 | +0.41 | +0.40 | +371 |
| vs best bid (ticks) | [0.5, 1.5) | 990 | 0.19 | +0.79 | -0.64 | -0.59 | -0.62 | +134 |
| vs best bid (ticks) | [1.5, 99.0) | 127 | 0.02 | +9.99 | -2.59 | -0.96 | +0.83 | +213 |
| level size at its price (sh, at bid) | [0.0, 20.0) | 730 | 0.11 | +2.51 | +0.06 | +0.31 | +0.61 | +263 |
| level size at its price (sh, at bid) | [20.0, 60.0) | 970 | 0.15 | +0.59 | -0.13 | +0.18 | +0.10 | +81 |
| level size at its price (sh, at bid) | [60.0, 200.0) | 1,290 | 0.19 | +1.86 | -0.02 | -0.26 | -0.57 | +330 |
| level size at its price (sh, at bid) | [200.0, 1000.0) | 2,123 | 0.33 | +0.78 | +0.32 | +0.26 | +0.47 | +234 |
| level size at its price (sh, at bid) | [1000.0, 1000000000.0) | 995 | 0.16 | -0.41 | +0.40 | +0.58 | +0.60 | -60 |
| fill / level size (at bid) | [0.0, 0.1) | 3,040 | 0.36 | +0.45 | +0.56 | +0.61 | +0.78 | +146 |
| fill / level size (at bid) | [0.1, 0.5) | 1,010 | 0.18 | +0.62 | +0.13 | -0.03 | -0.43 | +99 |
| fill / level size (at bid) | [0.5, 0.9) | 229 | 0.05 | +0.67 | +0.09 | +0.51 | -0.54 | +31 |
| fill / level size (at bid) | [0.9, 1000000000.0) | 416 | 0.10 | +1.02 | -0.04 | +0.37 | +0.91 | +96 |
| own-side imbalance | [-1.01, -0.6) | 1,936 | 0.29 | +0.91 | +0.08 | +0.14 | +0.14 | +242 |
| own-side imbalance | [-0.6, -0.3) | 777 | 0.12 | +0.46 | +0.19 | +0.12 | -1.17 | +50 |
| own-side imbalance | [-0.3, 0.3) | 1,357 | 0.21 | +1.80 | +0.20 | +0.23 | +0.79 | +345 |
| own-side imbalance | [0.3, 0.6) | 726 | 0.11 | -1.22 | +0.18 | +0.10 | -0.65 | -127 |
| own-side imbalance | [0.6, 1.01) | 1,312 | 0.21 | +1.76 | +0.22 | +0.37 | +0.99 | +338 |
| BTC 15m mid move last 1 s (c, toward token) | [-99.0, -1.5) | 1,318 | 0.19 | +0.25 | -0.39 | +0.07 | -0.35 | +44 |
| BTC 15m mid move last 1 s (c, toward token) | [-1.5, -0.25) | 1,654 | 0.29 | +1.37 | +0.06 | +0.03 | -0.01 | +356 |
| BTC 15m mid move last 1 s (c, toward token) | [-0.25, 0.25) | 2,453 | 0.37 | +0.47 | +0.31 | +0.29 | +0.48 | +158 |
| BTC 15m mid move last 1 s (c, toward token) | [0.25, 1.5) | 349 | 0.05 | +1.76 | +0.60 | -0.13 | +0.11 | +85 |
| BTC 15m mid move last 1 s (c, toward token) | [1.5, 99.0) | 273 | 0.03 | +6.05 | +2.02 | +2.45 | +5.76 | +187 |
| alt 15m move last 500 ms (c, toward token) | [-99.0, -0.75) | 2,251 | 0.35 | +1.23 | -0.19 | -0.20 | -0.26 | +396 |
| alt 15m move last 500 ms (c, toward token) | [-0.75, -0.25) | 672 | 0.10 | -1.26 | +0.30 | +0.44 | -0.04 | -118 |
| alt 15m move last 500 ms (c, toward token) | [-0.25, 0.25) | 1,423 | 0.22 | +0.48 | +0.11 | +0.25 | +0.27 | +97 |
| alt 15m move last 500 ms (c, toward token) | [0.25, 0.75) | 469 | 0.07 | +1.80 | +0.46 | +0.70 | +0.78 | +120 |
| alt 15m move last 500 ms (c, toward token) | [0.75, 99.0) | 928 | 0.14 | +2.64 | +0.89 | +0.69 | +1.47 | +331 |
| ms since best prices changed | [0.0, 100.0) | 2,657 | 0.46 | +2.08 | -0.06 | +0.05 | +0.10 | +877 |
| ms since best prices changed | [100.0, 300.0) | 631 | 0.08 | +0.94 | +0.58 | +0.21 | +1.22 | +73 |
| ms since best prices changed | [300.0, 1000.0) | 841 | 0.12 | -1.73 | +0.30 | +0.31 | -0.58 | -184 |
| ms since best prices changed | [1000.0, 3000.0) | 849 | 0.11 | +1.30 | +0.35 | +0.45 | +0.76 | +135 |
| ms since best prices changed | [3000.0, 1000000000000.0) | 1,130 | 0.17 | -0.34 | +0.39 | +0.40 | +0.35 | -52 |

#### e29042f5d9… maker fills, BTC 15m, 11-14..18 (n 11,697) — dropped after step 1, reference only
| cut | bucket | fills | share of shares | settle c/share | mo 1 s | mo 5 s | mo 30 s | $ P&L |
|---|---|---|---|---|---|---|---|---|
| token price | [0.0, 0.1) | 1,885 | 0.14 | -2.52 | +0.40 | +0.48 | +0.54 | -597 |
| token price | [0.1, 0.25) | 1,731 | 0.13 | -0.46 | +0.24 | +0.67 | +0.97 | -105 |
| token price | [0.25, 0.4) | 1,660 | 0.14 | +2.50 | +0.16 | -0.42 | -0.09 | +577 |
| token price | [0.4, 0.6) | 2,915 | 0.26 | +0.59 | +0.49 | +0.81 | +0.89 | +264 |
| token price | [0.6, 0.75) | 1,510 | 0.14 | +0.47 | +0.37 | +0.92 | -1.03 | +109 |
| token price | [0.75, 0.9) | 1,557 | 0.15 | +3.90 | -0.08 | -0.35 | -0.06 | +977 |
| token price | [0.9, 1.01) | 439 | 0.05 | +3.47 | +0.16 | -0.17 | -0.43 | +286 |
| minutes left | [0.0, 1.0) | 1,643 | 0.10 | +2.82 | -0.30 | -0.51 | +nan | +493 |
| minutes left | [1.0, 3.0) | 2,808 | 0.23 | +0.42 | +0.39 | +0.81 | -0.42 | +168 |
| minutes left | [3.0, 5.0) | 1,474 | 0.13 | +2.48 | +0.25 | -0.18 | +0.12 | +564 |
| minutes left | [5.0, 10.0) | 2,457 | 0.23 | +0.08 | +0.30 | +0.35 | +0.24 | +32 |
| minutes left | [10.0, 15.017) | 2,670 | 0.24 | +0.91 | +0.41 | +0.57 | +0.79 | +372 |
| vs best bid (ticks) | [-99.0, -1.5) | 229 | 0.03 | +5.04 | +2.63 | +1.93 | +2.00 | +251 |
| vs best bid (ticks) | [-1.5, -0.5) | 370 | 0.04 | -0.45 | +1.30 | +1.60 | +1.23 | -32 |
| vs best bid (ticks) | [-0.5, 0.5) | 8,859 | 0.66 | +1.35 | +0.44 | +0.57 | +0.23 | +1,525 |
| vs best bid (ticks) | [0.5, 1.5) | 1,710 | 0.21 | +1.65 | -0.60 | -0.34 | -0.00 | +577 |
| vs best bid (ticks) | [1.5, 99.0) | 296 | 0.04 | -5.94 | -0.65 | -1.65 | -0.58 | -385 |
| level size at its price (sh, at bid) | [0.0, 20.0) | 1,206 | 0.10 | +3.14 | -0.43 | -0.46 | +0.09 | +551 |
| level size at its price (sh, at bid) | [20.0, 60.0) | 1,902 | 0.15 | +3.10 | -0.08 | -0.05 | -0.17 | +793 |
| level size at its price (sh, at bid) | [60.0, 200.0) | 2,802 | 0.23 | +1.57 | +0.26 | +0.46 | -0.21 | +629 |
| level size at its price (sh, at bid) | [200.0, 1000.0) | 3,950 | 0.35 | +1.32 | +0.36 | +0.41 | +0.37 | +795 |
| level size at its price (sh, at bid) | [1000.0, 1000000000.0) | 1,604 | 0.14 | -3.62 | +1.00 | +1.20 | +1.08 | -830 |
| fill / level size (at bid) | [0.0, 0.1) | 5,878 | 0.35 | +1.19 | +0.71 | +0.89 | +0.60 | +718 |
| fill / level size (at bid) | [0.1, 0.5) | 1,966 | 0.19 | +0.99 | +0.32 | +0.27 | -0.33 | +316 |
| fill / level size (at bid) | [0.5, 0.9) | 412 | 0.04 | +2.83 | +0.04 | -0.30 | -0.47 | +213 |
| fill / level size (at bid) | [0.9, 1000000000.0) | 603 | 0.08 | +2.10 | -0.28 | +0.30 | +0.11 | +279 |
| own-side imbalance | [-1.01, -0.6) | 3,241 | 0.27 | +0.81 | -0.15 | -0.07 | -0.31 | +364 |
| own-side imbalance | [-0.6, -0.3) | 1,460 | 0.13 | -1.06 | +0.51 | +0.59 | -0.57 | -227 |
| own-side imbalance | [-0.3, 0.3) | 2,514 | 0.22 | +1.50 | +0.23 | +0.08 | +0.08 | +564 |
| own-side imbalance | [0.3, 0.6) | 1,447 | 0.13 | +1.54 | +0.34 | +0.25 | +0.08 | +331 |
| own-side imbalance | [0.6, 1.01) | 2,802 | 0.24 | +2.22 | +0.64 | +1.10 | +1.40 | +904 |
| BTC 15m mid move last 1 s (c, toward token) | [-99.0, -1.5) | 4,010 | 0.34 | +0.10 | +0.00 | +0.02 | +0.02 | +60 |
| BTC 15m mid move last 1 s (c, toward token) | [-1.5, -0.25) | 2,620 | 0.25 | -0.53 | +0.16 | +0.25 | +0.15 | -225 |
| BTC 15m mid move last 1 s (c, toward token) | [-0.25, 0.25) | 3,283 | 0.25 | +2.00 | +0.55 | +0.73 | +0.64 | +859 |
| BTC 15m mid move last 1 s (c, toward token) | [0.25, 1.5) | 640 | 0.06 | +2.51 | +0.74 | +0.76 | -0.07 | +238 |
| BTC 15m mid move last 1 s (c, toward token) | [1.5, 99.0) | 837 | 0.07 | +8.14 | +0.85 | +1.23 | +0.33 | +935 |
| alt 15m move last 500 ms (c, toward token) | [-99.0, -0.75) | 4,317 | 0.37 | +0.73 | -0.29 | -0.11 | -0.28 | +455 |
| alt 15m move last 500 ms (c, toward token) | [-0.75, -0.25) | 1,085 | 0.09 | +1.31 | +0.22 | +0.20 | -0.29 | +208 |
| alt 15m move last 500 ms (c, toward token) | [-0.25, 0.25) | 1,950 | 0.16 | -0.42 | +0.27 | +0.64 | +0.45 | -115 |
| alt 15m move last 500 ms (c, toward token) | [0.25, 0.75) | 1,036 | 0.09 | +3.54 | +0.37 | +0.25 | +0.31 | +566 |
| alt 15m move last 500 ms (c, toward token) | [0.75, 99.0) | 2,627 | 0.23 | +2.28 | +1.25 | +1.29 | +1.09 | +881 |
| ms since best prices changed | [0.0, 100.0) | 5,025 | 0.51 | +2.00 | -0.06 | +0.07 | +0.27 | +1,752 |
| ms since best prices changed | [100.0, 300.0) | 1,675 | 0.12 | -0.19 | +0.60 | +0.33 | -0.24 | -38 |
| ms since best prices changed | [300.0, 1000.0) | 1,996 | 0.14 | -1.90 | +0.84 | +0.91 | -0.13 | -453 |
| ms since best prices changed | [1000.0, 3000.0) | 1,713 | 0.12 | +1.29 | +0.55 | +0.90 | +0.68 | +269 |
| ms since best prices changed | [3000.0, 1000000000000.0) | 1,055 | 0.08 | +2.89 | +0.57 | +0.66 | +0.67 | +406 |

**What the cuts show (239e726f1f…):**
- **At / behind / inside the bid:**
  - 69% of its maker shares fill **at the best bid** (+0.33¢ at 1 s).
  - Fills one tick *inside* the spread are adversely selected (−0.64¢ at 1 s), like our improve orders.
  - Fills behind the best bid (an order left resting under a better level) have the best markouts (+1.2 to +3.2¢).
- **Queue:** the best markouts come where its fill is a small slice of a thick level (fill < 10% of the level: +0.56¢ at 1 s; levels ≥ 1,000 shares: +0.40¢). An order that has rested in a large level for a while gets filled by ordinary flow. Our newcomer behind the same displayed size only fills when the level is run through.
- **Price band (selection):** settlement profit is in the tokens it ends up holding at **60–100¢ (+2.2 to +5.4¢/share, +$1,377)**. Its longshot fills **< 10¢ lose −1.5¢/share (−$561)**, despite positive short markouts there. The paired other side mostly expires worthless.
- **Timing / signals:**
  - Fills right after a book change (< 100 ms calm) carry the most settle P&L (+$877) with ~0 markout.
  - Fills after a BTC 15m move of ≥ 1.5¢ toward the token, or an alt 15m move ≥ 0.75¢ toward it, are its best (+6.1 / +2.6¢ settle, +2.0 / +0.9¢ at 1 s), but they are 3–14% of shares.
  - Imbalance at the fill shows no clear pattern.
- **Minutes left:** positive with < 3 minutes left (+2.6 / +1.1¢) and 5–10 minutes (+2.0¢); negative with 10–15 minutes left (−2.0¢).

## 4. Queue position or selection?
**Both, and only the markout part is robust out of sample.**
- **The queue part** is real but small: ≈ +0.2¢/share at 1–5 s on fills at the best bid, positive in-sample (CI > 0) and weaker out of sample (+0.11¢ [−0.02, +0.23]).
  - It comes from being in the queue early, inside thick levels, which a newcomer landing in 55–190 ms behind all displayed size can't copy. Our sim of the newcomer is −1.1¢.
  - That's the main lesson: the recorded book can't hand us their queue place, so the "always at the best bid" style isn't copyable by joining late.
- **The rest of the profit is at settlement**, i.e. selection, mainly *which side ends up as the held position*: favourites at 60–100¢ earn, the unpaired longshot side loses.
  - In-sample that is ~+1¢/share over the markout; out of sample it shrinks to +0.3¢ with a CI spanning 0.
  - The second wallet (e29042f5d9…) lost its settlement edge out of sample entirely.

**If I had to freeze a selection rule** (not tested on 11-17/18, as asked):
- **Name:** `F15-fav-join`, a BTC 15m post-only BUY 5 at the best bid of the token whose best bid is 0.60–0.90.
- **When:** with 1–10 minutes left, only when the level already shows ≥ 200 shares (so that we join a thick level, as the wallet's best fills do).
- **Hold:** rest until 30 s before the close or until filled, no pulls; one order per token per window; hold to settlement.
- **Pass/kill on ≥ 10 fresh days from 2026-11-19:**
  - pass = settle market-CI low > 0 and 1 s markout ≥ 0;
  - kill = CI high < +0.5¢/share or 1 s markout < −0.5¢ on the first 5 days.
- **Expectation:** our own Part 2 sim already shows joining 60–90¢ tokens late gets −1.1 to −1.4¢ at 1 s. So I expect it to fail for the queue reason above, unless the order is placed early enough to sit in front.
bf36c65 2026-11-18 17:35:30 +0000 alts 5m: live bid rule sim (caps, lead, pair cost, 2 s re-entry) + report tables; dev run done, before opening the 11-17 holdout
be3c2d3 2026-11-18 12:47:09 +0000 15m makers: Polymarket-only fill dissection (mk_wallets), act_rec fills --no-binance, OOS + markouts + cuts report
7a3b323 2026-11-18 10:04:34 +0000 late dump: holdout run, tables and report
a8cc38e 2026-11-18 10:02:03 +0000 late dump: 0xb1d304 dissection (Polymarket only), late favourite-maker sim + report, frozen cells before the 11-17 holdout
879fc1d 2026-11-18 03:54:33 +0000 15m study: census fee-sentinel fix, holdout runner, result tables and reports
ubuntu@ip-172-31-25-97:~/overnight-wt$ 