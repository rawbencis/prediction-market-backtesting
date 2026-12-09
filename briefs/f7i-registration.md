# F7i: registration (R-D4, R-D5) and live probe, frozen 2026-11-17 ~14:30 UTC

Source: overnight report 2026-11-17, §4 (`~/overnight-wt/frozen/F7i.json`, `frozen/F3i.json`, commit `fe49081`). Rules unchanged from the frozen JSON. The pass criteria were amended by the operator **before any R-D4/R-D5 data was read**: the settle bar was lowered to what the mechanism produces, the ~+0.6–0.9¢ 1 s markout.

## Live probe verdict (2026-11-17, dublin 2): the frozen rule has no edge from this setup
Based on the 17:41–18:50 UTC run (commit `bca624b`): 276 orders timed by Polymarket's private order feed, 15 fills, no halts.

| Measured (private feed) | p10 | p50 | p90 |
|---|---|---|---|
| Decision → order placed, sent at a new-best-level event | 106 ms | 193 ms | 559 ms |
| Pull signal → cancelled, for an order already resting | – | 89 ms | 159 ms |
| Some order at our intended price, after our decision | 3 ms | 53 ms | 207 ms |

- **76% of orders (210 of 276) had a pull signal before they landed.** They rested a median 163 ms and 14 filled (6.7%), with a 1 s markout of −0.12¢.
- **Orders that landed before any signal (65) were protected by the pull but never filled** (0 of 65; median 228 ms in the book).
- **Another order was already at our price before ours landed in 270 of 276 cases.** The rule assumes we're alone at the front there.
- 1 s markout over all fills ≈ 0.00¢; 5 s +1.6¢; settled −$0.87. The simulation predicted a markout of about 0 at 120 ms delays, and it assumed 22 ms.
- **Why:** a new best level in the BTC book is already the footprint of faster makers. Reacting to it lands us ~200 ms behind them.
- The pre-set bar (cancel ack p50 ≤ 60 ms, live 1 s markout ≥ +0.4¢) is failed on trusted numbers. The live F7i run is stopped.

**How the day got there (so the earlier notes aren't misread)**
- Runs before 17:41 UTC used one HTTP connection shared by all threads. Requests interfered: acks took 1–2.5 s in one mode, two orders 100 ms apart were acked in the same millisecond, and a post and its cancel failed together. Fixed in `bca624b` (one connection per thread). Timings from those runs are not reliable.
- The "visible in the public book" check can't identify our own order when others quote the same price. The private feed (`88773bd`) replaced it.
- A verdict from ack times was written at ~15:20 UTC, withdrawn at ~17:00 UTC, and is now confirmed by the private-feed measurement.

**Runs (5-share orders, one wallet; all exploratory)**

| Run (UTC) | Config | Orders / fills | Settled P&L |
|---|---|---|---|
| 14:05–14:50 | frozen rule, shared connection | 137 / 20 | −$0.21 |
| 15:33–15:40 | quiet 1 s, offset −1 | ~97 / 2 | −$1.38 |
| 16:05–16:50 | quiet 1 s, offset +1, pair cap 0.99, imbalance 5 | 13 / 5 | +$1.20 |
| 17:09–17:10 | frozen trigger + early cancel (halted after 68 s) | 3 / 0 | $0 |
| 17:41–18:50 | same, one connection per thread, private feed | 276 / 15 | −$0.87 with one fill unsettled |

- Wallet: $46.80 at the start. Every halt reconciled clean (venue fills = ledger, 0 open orders).
- Offset −1 (behind the best bid) only catches sweeps. Quiet + improve can rarely quote (one-tick spread ~75% of the time).
- With the pair cap, the hedge completed pairs at 73–90¢ in 3 of 8 windows in the last run.

## Measured scenario for recorded-data tests (`live`, from the private feed)
- Book seen +9 ms.
- Order placed: +190 ms when sent as the BTC book moves (p10 106, p90 559); about +55 ms when the BTC best prices were unchanged for 1 s (ack time from the single-request probe; ack ≈ placement was verified in event mode).
- Cancel of a resting order: +90 ms after the signal (p90 160).
- Taker hold 150 ms.
- **Queue:** if our price level already exists when we land, we are behind its displayed size.
- The `live_ack` / `live_lean` scenarios named earlier today are superseded by this one.

## Consequence for R-D4/R-D5 (recorded before any R-D4/R-D5 data is read)
- The registered rules and criteria stand as written, on the `dublin` scenario.
- The `live` scenario above is added as a descriptive read.
- **For any live-money decision, `live` is the number that counts.** A pass on `dublin` that fails on `live` is treated as no edge for live trading from this setup.

## Next ideas (untested)
- **Alt-triggered entry:** send the BTC order when the alt books move, ~150–200 ms before the BTC book does, which is about our landing delay. Polymarket data only.
- **Resting hedge:** after a fill, rest the other side at a price that completes the pair under $1; it needs no fast cancel.
- **Both sides at once** (operator's idea): the pair maker; earlier studies found the one-leg fills lose more than the pairs earn.
- All three go to recorded data first, under the `live` scenario.

## Tools (branch `research/f7i-live`, latest `bca624b`)
- Settings: `F7I_OFFSET_TICKS`, `F7I_PAIR_MAX`, `F7I_MAX_IMBALANCE`, `F7I_TTL_S`, `F7I_QUIET_MS`, `F7I_EARLY_CANCEL`, `F7I_USER_FEED`.
- Modes: `--selftest`, `--latency`, `--latency-events [--alts]`, `--userfeed`, `--reconcile`; `f7i_report.py [DAY] [HH:MM]`.
- Each fill logs a 1 s and 5 s markout; `user.jsonl` holds the private feed's events.

## Count window
- Both tests count from **2026-11-18 00:00 UTC**.
- 2026-11-17 00:00–05:00 was already looked at by the overnight check, so 11-17 isn't counted.
- The 14-day read is on ~2026-12-02.

## R-D4 = F7i-B (volume version)
- **Rule:**
  - On a BTC 5m UP book row with a new best bid (rise) or new best ask (fall), level ≥ 5 shares, ≥ 20 s left: if the spread is ≥ 2 ticks and the new level is still best at row + book delay, post-only BUY 5 one tick inside the spread on that side.
  - One live order per side.
  - Pull at the first of:
    - out (improved past us);
    - any ETH/SOL/XRP/DOGE 5m UP mid ≥ 0.5¢ against us within 500 ms;
    - 5 s TTL.
  - Hold to settlement.
- **Primary evaluation:** `dublin` scenario, **strict** through-print fill model (`dsim_strict.py`), pess queue.
- **Pass** (≥ 14 counted days), all of:
  - ≥ 500 fills;
  - net ≥ **+0.5¢/share** against settlement;
  - day-bootstrap 90% CI lower bound > 0;
  - mean 1 s markout ≥ +0.4¢.
- **Kill:**
  - day-CI upper bound < +0.5¢ after 14 days; or
  - mean 1 s markout ≤ 0 on 3 consecutive days (the mechanism is gone).
- **Descriptive only:** the `live` scenario; 5 s and 30 s markouts (only while the mid exists and > 30 s left); dsim fill model; `dublin_p90` and `tokyo` scenarios; by price band and hour.

## R-D5 = F7i-A (selective version)
- **Rule:** R-D4 plus own-side imbalance > 0.6 at decision, and also pull when the opposite best moves toward us or our level's size drops below 50%.
- **Pass:** ≥ 14 days, ≥ 500 fills, net ≥ +1.5¢/share, day-CI lower bound > 0, 1 s markout ≥ +0.8¢. Not amended.
- **Kill:** day-CI upper bound < +1.0¢ after 14 days, or 1 s markout ≤ 0 on 3 consecutive days.

## Live probe setup (dublin 2)
- **Code:** `rawbencis/poly-maker`, branch `research/f7i-live` (`research/f7i_live/`).
- **Wallet (operator decision 2026-11-17):** the R-D3 live wallet (`0xBf9E…b1AB`; SSM `/rd3-live/`). R-D3 live was never started; `rd3-live.service` is parked as `rd3-live.service.parked`. The shared kill switch is `/rd3-live/ENABLED`.
- **Probe caps** (drop-in `f7i-live.service.d/wallet.conf`): ≤ 10 shares per window and side; open risk ≤ $30 with pairs at $1; daily loss cap $15; minimum cash $5; ≤ 120 orders a minute.
- **Implication for R-D3 live:** its order is sent at a Binance move, the same busy moment, and is then held ~150 ms as a taker. Expect it to match ≥ 300 ms after the trigger.
