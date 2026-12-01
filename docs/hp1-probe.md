# HP1 live probe (`hp1/probe.py`)

A descriptive live probe of the frozen HP1 hour-end pair on Lighter. It is **not** the judge: the frozen forward test
(`frozen/HP1_plan.json`, dev from 2026-12-05) stays the judge. The probe measures what a replay cannot:

- whether both quotes can be hit at once;
- how often one leg is left alone;
- the real send → match time of each leg;
- how often a pair under $1 shows at the quotes.

It trades 5-share clips on the lp-arb probe's Lighter account (about $17).

## How it works

**Pair (frozen).** In the last 15 minutes of hour T, the 1h market (epoch T) and the hour's last 15m market
(epoch T+2700) settle on the same Chainlink price at T+60m. `lo` is the market with the lower strike and `hi` the
other. Up(lo) + Down(hi) pays at least $1, and $2 when the price ends between the strikes (1,502/1,502 history
hours). The probe imports `legs` (lo/hi), `QMIN` and the fee from `lf1/pair.py` / `lf1/common.py` and does not copy
them. `pair_cost` is pair.py's expression `pa + pb + fee(pa) + fee(pb)`.

`test_identical_triggers_to_pair_py` replays the same synthetic books (`pair.synth_hour`) through
`pair.simulate_hour` (cell `hard_X0`) and through `Probe.evaluate` at pair.py's event times. The two produce
identical trigger times: 658/658 over 30 hours with a 3 s 1h lag and near strikes, plus the other two scenarios.
Moving the probe's threshold to $1.02 or $0.99 makes the test fail.

**Trigger (hard pairs only).** Both conditions:
- cost = ask(Up, lo) + ask(Down, hi) + 0.01·p·(1−p) per leg ≤ **$1.00**;
- both top sizes ≥ 5.

Down ask on hi = 1 − Up best bid, and its size is the bid size. The re-trigger rule is pair.py's: only ≥ 1 s after
the last attempt, and only on a changed (ask, size, ask, size) quote. The probe evaluates on every book message and
on a 0.5 s tick, so a quote held through the 1 s cool-down is picked up without a new book message. The tick plays
the role of pair.py's Chainlink-candle events.

Every stretch with cost ≤ $1.02 and both sizes ≥ 5 is one `near` record, written when it ends, with its start,
duration, min cost and update count. Near stretches are logged only, never traded. Soft pairs are not traded.

**Strikes (deviation from the brief; read this).** The brief says strikes come from each market's `start_price` in
the events metadata. Live, that field is **absent on every active market**. Lighter publishes `start_price` together
with `settlement_price`, when the market settles (checked 2026-12-01 23:00 UTC on the 22:00 1h and 22:45 15m markets).
So the probe takes:

- **K1** (1h strike) = `settlement_price` of the same asset's 15m market that **ended at T**;
- **K2** (15m strike) = `settlement_price` of the 15m market that **ended at T+45m**.

On history (lf1 identity cache, 2026-10-27..11-27) these equal the next market's `start_price` on **1,502/1,502**
asset-hours for both K1 and K2. A market's own `start_price` wins if Lighter ever publishes it live.

Strikes are polled every 10 s from T+44m40s. No trade in the hour if either strike is still unpublished at T+60m−3s
(`strike_missing`) or the strikes are equal (`strikes_equal`). The cost of this rule: the predecessor 15m market
settles a few minutes after it ends, so the probe can trade only from that moment. Each `hour` record carries
`strikes_at` = seconds after T+45m when both strikes were in, and `src` with the settlement status
(`in-settlement` / `settled`).

**Execution.**
1. Size 5 shares per leg. Skip (`min_size`) if either market's `min_base_amount` is above 5 (it is 5.0 today).
2. Both IOC limits go out at the asks seen:
   - buy Up on lo at its ask;
   - sell Up on hi at its bid, which is the Down buy at 1 − bid.

   Both are signed with **consecutive nonces taken under the SDK's nonce lock** and sent in **one `sendTxBatch`
   request**. The gap between the two sends is 0 by construction (one HTTP request), and the `pair` record carries
   `send_gap_ms`. IOCs use the nil expiry (`lp_arb.probe.ioc_order_args`).
3. Each leg's authoritative status is polled (`account_orders`, every 0.3 s, ≤ 3 s). No terminal status → `halt`
   (ambiguous). The same applies to a batch request that errors in transport.
4. **Both filled**: `pair`, held to settlement.
5. **One leg filled (lone leg)**: one retry of the missing leg at its fresh ask, sent within 1 s of the outcome being
   known. It goes only if filled-leg price + fee + fresh ask + fee ≤ $1.00, the fresh size covers the missing
   quantity, the quantity is ≥ the market minimum, and the hour is not in its last 3 s. Otherwise `lone_leg`: the leg
   is held to settlement and never sold. A partial fill leaves an excess below the 5-share minimum, which cannot be
   sent, so it becomes a lone remainder.
6. After a lone leg, no new attempt in that asset-hour. One attempt in flight at a time. No sends in the last 3 s of
   the hour.
7. Ten and thirty seconds after a fill, the probe reads the order's trades. The `match` record carries the exchange
   trade timestamps, `send_to_match_ms` and the fee as charged (`lp_arb.probe.lighter_fee_charged`).

**Dry mode** (`--mode dry`, default) runs the same code with `SimLighter`. An IOC walks the live book 160 ms after
sending, which is the arb probe's measured 153–167 ms. No credentials are loaded and boto3 is never imported (a test
asserts it). Dry logs live in `~/hp1-probe-dry` and carry `mode: dry`. The ledger reads only its own mode, so dry and
live can never mix. Dry has no settlement and no P&L: the hour's simulated legs are dropped at hour end (`release`).

## Limits (constants at the top of `hp1/probe.py`)

| limit | value |
|---|---|
| trigger | cost after fees ≤ $1.00, both sizes ≥ 5 |
| clip | 5 shares per leg |
| open cost (price + fee of unsettled legs) | $15; also skip if the tracked free balance is short |
| realised loss | $5 per UTC day, $10 in total → open nothing, write `~/hp1-probe/STOP` |
| attempts | 20 (then `attempt_cap`) |
| duration | 14 days from the first live `start` record (then `day_cap`) |
| kill switch | `~/hp1-probe/STOP` exists → open nothing new |
| in flight | one attempt at a time |
| end of hour | no sends in the last 3 s |
| start-up (live) | any position or open order the log does not explain → `reconcile_fail`, no trading |
| disk | free < 10 GB → exit |
| log | < 5 MB/day (then paused until the UTC day rolls) |

"Realised" is booked at settlement per market: payout − (price + model fee). The ledger rebuilds the following from
the probe's own live log at every start, so the limits survive restarts:
- open legs;
- realised P&L;
- the attempt count;
- the first start.

## Collateral (answer, from `docs/probe.md` on `research/lp-arb-probe`)

**A buy at price P locks P per share. A sell at P (a Down buy) locks (1 − P) per share, which is the Down price.**
Lighter's binary options are fully collateralised in USDC, with no leverage, funding or liquidation. IOCs are funded
at fill time. Settlement credits USDC automatically, with no claim step and no fee. If no outcome can be determined,
both sides settle at 0.50. (Sources: docs.lighter.xyz binary-options trading-and-fees and positions-and-settlement,
read 2026-11-25.)

So a 5-share pair locks 5 × (ask_lo + ask_hi) ≤ $5 plus about $0.025 of fees. The $15 open-cost cap allows about
3 open pairs on the ~$17 account.

This was **not** checked against the live account's free balance in the dry run. A public `account` read needs the
account index, and that is in SSM, so it is not readable without credentials. The first live `balance` record
(within 60 s of start) shows `free`; after the first fill, `free` should drop by the leg costs.

## Records (`~/hp1-probe/YYYY-MM-DD.jsonl`, UTC)

`start`, `reconcile` / `reconcile_fail`, `hour` (strikes, sources, lo/hi, market ids, `strikes_at`), `near`,
`trigger`, `order` (per leg: `t_send`, `t_ack`, `t_done`, `exch` order timestamps, coid, nonce, tx hash, filled qty,
price, model fee, cost), `retry`, `pair`, `lone_leg`, `nofill`, `match` (exchange trade timestamps, send→match ms, fee
charged), `skip` (reason; at most one per reason per 5 s per asset-hour, all counted in `hour_end.counts`),
`hour_end`, `settle` (per market: outcome, payout, cost, pnl), `settle_hour` (pair payoff per pair-share, lone qty,
free balance before/after), `identity_fail`, `stop_written`, `halt`, `balance` (60 s), `health` (60 s), `error`,
`stop`.

**The probe's own fills land in the recorded books** (`~/lighter-data`, `~/lighter-data-1h`) that the frozen HP1
forward test replays. Every order is logged with `mid`, `t_send`, exchange order times and client order id, and its
trades with exchange timestamps (`match`), so those moments can be identified and examined in the forward data.

## Operator runbook

1. **Before the first start.**
   - `lp-arb-probe` must be stopped and must stay stopped: both probes use the same account and API key, so nonces
     would collide. Check: `systemctl is-active lp-arb-probe` → `inactive`, and `ls ~/lp-arb/probe/STOP`.
   - The account should hold only USDC. The arb probe's read-only check shows Lighter balance, positions and open
     orders (it also loads its Polymarket parameters; places nothing):
     `cd /home/ubuntu/lp-arb/probe-code && /home/ubuntu/lp-arb/probe-venv/bin/python lp_arb/probe.py --mode check`.
     `lighter.positions` and `lighter.open_orders` must be empty. The probe refuses to trade anyway
     (`reconcile_fail`) if they are not.
   - `~/hp1-probe/` must not exist yet, or must hold only earlier live hp1 logs. Remove a stale `~/hp1-probe/STOP`.

2. **Pin, install, start** (replace `<commit>` with the reviewed commit of `research/hp1-probe`):
   ```
   git -C /home/ubuntu/hp1-probe-code fetch origin research/hp1-probe
   git -C /home/ubuntu/hp1-probe-code worktree add --detach /home/ubuntu/hp1-probe-live <commit>
   cd /home/ubuntu/hp1-probe-live && /home/ubuntu/hp1-probe-venv/bin/python -m pytest hp1/test_probe.py -q -p no:cacheprovider
   sudo cp /home/ubuntu/hp1-probe-live/deploy/hp1-probe.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl start hp1-probe
   ```
   Do **not** `enable` it until the first day is reviewed. The venv `/home/ubuntu/hp1-probe-venv` is already built.
   To rebuild: `python3 -m venv /home/ubuntu/hp1-probe-venv && /home/ubuntu/hp1-probe-venv/bin/pip install -r deploy/hp1-probe-requirements.lock`.

3. **First hours: what to watch.**
   ```
   journalctl -u hp1-probe -f                                    # quiet; any traceback = stop
   tail -f ~/hp1-probe/$(date -u +%F).jsonl | grep -vE '"kind":"(health|balance|skip)"'
   ```
   - `start`, then `reconcile` with `"ok":true`. `reconcile_fail` means no trading: read `problems`.
   - First `balance`: `free` ≈ $17, `positions` `{}`, `open_cost` 0.
   - Each hour around T+45m plus a few minutes: an `hour` record per asset with both strikes, `lo`, `strikes_at`.
     `skip` `strike_missing` for a whole hour means the settlement listing changed. Look at it.
   - A trigger runs `trigger` → `order` ×2 (same `t_send`) → `pair`, or `retry` → `lone_leg`, or `nofill`.
     `order.status` `rejected` with `local: true`, or any `halt`, stops trading until a restart: look at `reason`.
   - After the first fill, the next `balance.positions` must show the market id(s) (±5). **If it stays `{}`, positions
     are not being read and the reconcile is blind: stop and report.**
   - 10–30 s after a fill: `match` with `send_to_match_ms` (expect ~150–170 ms) and `fee_charged` ≈ the model fee.
   - A few minutes after T+60m: `settle` per market, then `settle_hour` with `payoff_per_pair_share` ≥ 1.
     `identity_fail` writes STOP. `settle_unknown` means the outcome did not arrive within an hour: check the account
     by hand.

4. **Stop.**
   ```
   touch ~/hp1-probe/STOP            # open nothing new
   sudo systemctl stop hp1-probe     # SIGTERM: an attempt in flight finishes and is logged (<= 15 s)
   ```
   Open legs settle on their own. On the next start the ledger is rebuilt from the log and their `settle` is booked
   (`restart: true`). Remove `~/hp1-probe/STOP` before a restart, or the probe runs but skips every trigger.

Counts from any run: `/home/ubuntu/hp1-probe-venv/bin/python hp1/dry_summary.py ~/hp1-probe --mode live`.

## Reused code

| piece | from | how |
|---|---|---|
| frozen pair: `legs`, `QMIN`, fee | `lf1/pair.py`, `lf1/common.py` (`research/lighter-late-fav` @028c14f; unchanged since d3b7d87) | imported |
| Lighter client, IOC args (nil expiry), positions (`bo_positions`), charged fee, redaction, SSM paths, pins | `lp_arb/probe.py` @ea8631f (`research/lp-arb-probe`), copied unchanged | imported (`binary_client_class`, `ioc_order_args`, `Redactor`, `ScrubStream`, `lighter_fee_charged`, `PINNED`) |
| Stat_Arb `LighterClient` | `~/Stat_Arb` @b7ef8d3 | via the arb probe's hash-pinned import; live refuses on a changed file or another lighter-sdk |
| book, websocket URL, REST helper | `lp_arb/paper.py` | imported |

New code: the trigger loop, the batch send (`LiveLighter._send`), the ledger, strikes, settlement and logging.
`lighter-sdk` 1.1.8 @56b3537, the same as the arb probe.

Rate use (shared per-IP limit, 60/min) per hour:
- market lookups: 4;
- strike polls: ≤ 6/min per asset, only until both strikes are in;
- one account read per minute.

Per attempt: one batch, ≤ 20 status polls, and 2 trade reads per filled leg 10–30 s later.
