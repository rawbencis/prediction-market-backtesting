# F7i live: variant comparison on one wallet (from 2026-11-17 evening)

Operator decision 2026-11-17: keep F7i running live for data and maker rebates (it has been the closest to breakeven of anything run so far), and compare variants. Exploratory; none of this is the registered R-D4/R-D5 test (see `f7i-registration.md`). Wallet evidence behind `bid`/`vol`: `maker-13c621-dissection.md`.

## Cumulative result to 2026-11-19 08:31 UTC (halt), all fills on this wallet
Reconciled clean at the halt: venue 938 orders / 5,434.81 shares = ledger; 0 open orders; cash $21.49.

**Rebates actually paid** (daily, ~01:00 UTC, for the previous UTC day): 11-17 $1.85 (estimate $1.85); 11-18 $10.00 (estimate $10.53). The estimate 0.014·p·(1−p) per filled share is accurate to ~5%; the realised rate is about **0.30¢ per filled share**.

| Cut | Fills | Shares | Settled | ¢/share (± 1 SE) | Wins vs price-implied (z) | 1 s markout | Rebate est |
|---|---|---|---|---|---|---|---|
| **All** | 938 | 5,435 | −$57.50 | −1.06 (± 1.58) | 408 vs 418.6 (−0.7) | −0.62¢ | $16.88 |
| UTC 11-17 | 130 | 623 | −$1.59 | −0.26 (± 4.11) | 56 vs 56.7 (−0.1) | −0.63¢ | $1.85 (paid $1.85) |
| UTC 11-18 | 587 | 3,349 | −$52.37 | −1.56 (± 2.01) | 256 vs 263.5 (−0.7) | −0.62¢ | $10.53 (paid $10.00) |
| UTC 11-19 | 221 | 1,463 | −$3.54 | −0.24 (± 3.21) | 96 vs 98.3 (−0.3) | −0.63¢ | $4.49 |
| `bid` | 533 | 3,315 | −$24.95 | −0.75 (± 2.10) | 238 vs 240.4 (−0.2) | −0.48¢ | $10.60 |
| `f7i` | 218 | 1,213 | −$15.65 | −1.29 (± 3.22) | 90 vs 95.0 (−0.7) | −0.83¢ | $3.47 |
| `vol` (stopped 11-18) | 121 | 600 | −$16.38 | −2.73 (± 4.41) | 52 vs 54.9 (−0.5) | −0.90¢ | $1.96 |

Net of rebates (paid for 11-17/18, estimated for 11-19): about −$41.2, −0.76¢/share.

The script's split by order size is not shown: it labelled 807 fills averaging 5.9 shares as 7-share orders, which can't be right (order numbers are probably reused across restarts). A correct split needs fill times against the settings history below.

**Windows by what was held at the end:**

| Variant | Matched pair | Pair + extra | One side only |
|---|---|---|---|
| `bid` | 102, +$78.88 | 35, −$22.33 | 33, −$81.50 (1 of 33 had a winning fill) |
| `f7i` | 18, +$25.83 | 30, +$21.74 | 82, −$63.22 (29 of 82) |
| `vol` | 24, +$11.76 | 5, −$6.95 | 15, −$21.20 (1 of 15) |

**Reading (2026-11-19).**
- Fills are fairly priced at settlement in every cut (all |z| ≤ 0.7). Settled −1.06¢/share ± 1.58: not distinguishable from zero, but the point estimate is below the 0.30¢ rebate, so the best estimate net is about −0.76¢/share. Telling that from 0 at two standard errors needs ~20,000 shares (~10 days at 7 shares).
- Breakeven bar, now measured: settled ≥ −0.30¢/share.
- The 1 s markout is negative in every cut (−0.5 to −0.9¢): the short-term cost of being filled when someone sells into the bid. It doesn't show up at settlement in this sample.
- `bid`'s economics are pairs vs one-sided windows: pairs earn ~$0.77 a window, a one-sided window loses ~$2.47 and almost never wins.
- **`bid` stop rule** (set 11-18 ~08:45 UTC): after 300 more fills, stop if settled + actual rebate < −0.5¢/share. Read 2026-11-19 with the paid rate: `bid`'s ~400 fills since the rule are about −0.69¢ settled, **about −0.39¢ with 0.30¢ rebate → above the line, `bid` stays.**
- 11-18's −$52 came during the size changes (5 → 10 → 7 shares); 10-share windows ended with 7.8 unhedged shares on average vs 2.4 at 5.

## Halts and fixes
- 2026-11-19 08:31 UTC `ambiguous_submission`: HTTP/2 `ConnectionTerminated, last_stream_id 19999`. The server closes a connection after 10,000 requests; a post was in flight. Keepalive errors at 08:50 and 12:11 show the same. Fix `217e9bc`: each thread's client is replaced by the keepalive at 8,000 requests and unconditionally at 9,500.
- Earlier halts (11-17) were the shared-connection fault (`bca624b`) and a false `cancel_unconfirmed` (`71b5595`). Every halt so far reconciled clean.
- `pm_ws` "slow consumer" drops: ~1 an hour, auto-reconnect.

## Settings history (drop-in `f7i-live.service.d/wallet.conf`)
- 11-17 21:16 UTC: `F7I_ARMS=f7i,bid,vol`, 5-share orders, side cap 10, lead limit 5, daily cap $15, open risk $30.
- 11-18 ~08:45: `F7I_ARMS=f7i,bid` (`vol` dropped). Daily cap raised to $25 later that morning.
- 11-18 13:09: 10-share orders, side cap 20, lead limit 10.
- 11-18 ~14:40: 7-share orders, side cap 14, lead limit 7, daily cap $50 (above the wallet: only the $5 minimum-cash stop and the $30 open-risk cap bind).
- 11-19 restart with `217e9bc` proposed at 5 shares / daily cap $10 (operator to confirm).

## The variants (build `0cd0f8f`, branch `research/f7i-live`)
| Arm | Price | Enters | Leaves |
|---|---|---|---|
| `f7i` | one tick inside the spread | on a new best level | someone bids above us; any alt moves ≥ 0.5¢ against within 500 ms; 5 s |
| `bid` | at the best bid | on a new best level | 60 s; last 10 s of the window |
| `vol` | at the best bid | on a new best level, or whenever its side's top-of-book imbalance is ≥ 0.6; only then | 60 s; last 10 s of the window |

- One bot, one wallet; each 5-minute window belongs to one variant, picked by a hash of its start time.
- `bid` and `vol` have no reactive pull; every reactive rule tried in paper (two alts at 0.5¢ or 1¢, left two ticks behind, imbalance at our price) ended orders within about a second. Those rules remain in the code, switched off.
- Common: post-only buys, one live order per side, hold to settlement, pair cap 0.99, a side may lead the other by at most one order, two orders per side per window.

## Closed questions (11-18)
- Doubling the second leg: no (second legs win as their price implies).
- Forced hedging of one-sided windows: no (costs spread + fee; legs are fair).
- No first leg late in the window: no effect (`bid`/`vol` open almost all first legs with > 200 s left).
- Stale resting orders: fills after 10–60 s are no worse than quick fills.
- Candle-count lean: priced by the market (`candle-count-study.md`).

## How to read it
`f7i_report.py [DAY] [HH:MM]` per arm; the cumulative breakdown above is the one-off script from the 2026-11-19 chat. Rebate estimate: 0.014·p·(1−p) per filled share, confirmed against two daily payouts.
