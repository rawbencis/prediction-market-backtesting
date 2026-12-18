# lp-arb live probe (`lp_arb/probe.py`)

The smallest live test of the frozen T1 rule (Lighter × Polymarket, BTC 15m, pair cost after fees > 4¢ under $1).
It trades real money in tiny clips on two dedicated accounts (~$50 Lighter sub-account, ~$40 Polymarket) and stops
itself well before either could matter.

## 2026-12-18: changes for the venue as it is now (read this first)

The probe was built on 2026-11-26. Since then Polymarket moved BTC 15m to Protocol V2 (12-01) and to the NEX engine
(12-14), and the 11-26/27 live run was read. Five things changed in `lp_arb/probe.py`; the trigger (`paper.py`) is
untouched.

**0. Leg order: Polymarket first (`LEG_ORDER = "pm_first"`).**

What the live run of 11-26 to 11-27 09:10 UTC showed (Lighter first, hedge on Polymarket; `~/lp-arb/probe/*.jsonl`):

| | value |
|---|---|
| Lighter fills / hedged pairs / unhedged | 109 / 84 / 25 (23% of fills) |
| pairs | -1.95 c/share on 431 shares; 21 of 84 positive |
| $: pairs / unwinds / settlement of held leftovers / total | -8.40 / -5.57 / +7.53 / -6.44 |
| trigger -> hedge sent | 833 ms (501 ms designed wait + 330 ms Lighter confirmation); answer after a median 429 ms more |
| Polymarket ask when the hedge left, minus the trigger's price | median +4.0c, mean +4.7c (edge at the trigger: median 5.2c) |
| first hedge attempt filled | 50 of 109 |
| the same pairs if the hedge had filled at the trigger price | +8.6 c/share |
| Lighter quote still there 500 ms after the trigger | 109 fills of 131 entries (83%) |

Polymarket was the side that moved; Lighter stayed. So the order is reversed and the waits are gone:

1. At the trigger (next loop turn after the paper's `trigger` record), the gates: halted, reconcile, kill switch, daily
   loss cap, the test's stop rule, held cap, busy, meta, **Polymarket book confirmed by a snapshot requested <= 500 ms
   ago**, Polymarket connection healthy, no-fill cool-down, sizing. A refusal is a `skip`.
2. **Polymarket FAK BUY at the trigger's price**, q shares, no chase, no retry (`pm_order` with `leg: "first"`,
   `since_trigger_ms`). No fill: nothing happened, nothing is owed; that side of that window waits 2 s.
3. On a fill of f shares: **Lighter IOC for f** with the limit at the worst price that still locks >= 0 after both
   fees (`lighter_limit`; the IOC fills at book prices, so the limit costs nothing while the quote is there). Up to 3
   attempts in 2 s at that same limit (`l_order` with `purpose: "hedge"`).
4. What Lighter did not fill is **held to settlement** (`unhedged` with `venue: "pm"`, `held_cost_usd`). There is no
   Polymarket sell path. Held cost is capped at $10 per UTC day (`held_cap`).
5. A Polymarket order that is refused (not a lost race) or ambiguous: `halt`, with nothing sent to Lighter. A Lighter
   order that is ambiguous or refused after the Polymarket fill: `halt`, the Polymarket leg stays in the ledger.

The paper's +100/+300/+500 ms checks and the +250 ms `persist` record are still logged (`decides: false`) but decide
nothing. The 11-26 flow is still in the file (`LEG_ORDER = "lighter_first"`) and tested; it is not used.

**Stop rules, fixed before the first order** (counted over the live records of `--out`, so they survive a restart; when
one trips the probe logs `stop_rule` once and opens nothing more, `skip` reason `stop_rule`):

| rule | trips when |
|---|---|
| `fill_rate` | after 50 Polymarket attempts, fewer than 10% filled |
| `pairs_negative` | after 20 pairs, the pairs' locked P&L is below 0 |
| `unhedged_share` | after 20 Polymarket fills, more than 10% of them were left unhedged |

**The unhedged what-if.** After every Polymarket attempt, filled or not, a `mark` record 1, 5 and 30 s later holds the
bought token's bid/ask (`vs_mid_c` = its mid minus the price paid) and the Lighter book. With the window's outcome this
gives what the Polymarket leg alone was worth. Any directional variant (not hedging, hedging later, resting the hedge
on Lighter) is decided from these records, not before.

**Later-stage options (operator, 2026-12-18; not in this test).** Three ways to take some direction for an extra cent
or so, to be judged from the `mark` records and outcomes of real fills:

1. *Hold what Lighter does not fill instead of unwinding it.* Already in this build. The November run paid $5.57 to
   unwind 25 missed hedges; holding the leftover to settlement costs nothing in expectation.
2. *Rest the Lighter hedge as a maker order for a second or two, then cross.* Lighter makers pay no fee, so a fill
   saves the half-spread and the fee. The risk is the price running away during the wait, and the fills missed are
   the ones that would have helped most.
3. *Do not hedge at all.* Gains the half-spread and the fee in expectation only if the Lighter price is the right one.
   It is also R-D3's trade: there the orders that filled made -4.3 c/share while the ones that did not were worth
   +8.3c on paper.

**After the independent review of 7bc00b3 (PR #17):**
- A window holding only a Polymarket leg now settles after a restart: `pm_fill` carries the Lighter market id and the
  ledger keeps it.
- Nothing is opened once the probe is stopping (`skip` reason `stopping`).
- **Lighter socket alive:** no message of any kind from the Lighter socket for 5 s -> `skip` reason `lighter_silent`
  (`l_rx_ms` is on every first-leg `pm_order`). Not verified: how often that socket speaks when the book is quiet; if
  `lighter_silent` is common in the dry run, the limit is wrong, not the market. `STALE_GUARD` decides nothing under
  pm_first; its ages are still logged in `persist`.
- **A `halt` creates the `STOP` file.** The start-up reconcile now also refuses when the wallet holds more shares of a
  token than the log bought (an order that ended ambiguous and filled); fewer is a warning (the positions API can be behind).
- A Polymarket fill whose hedge was cut off by a stop or a crash is recorded as `unhedged` at the next start.
- The Lighter IOC is sent once; Stat_Arb's retry helper is no longer around the send (a retry after a timeout could
  have sent a second order).
- `--mode check` reads the ledger of `--out`. The Polymarket price is the book's own (not rounded to cents). An inline
  comment in an env file is not part of the value.
- **`pairs_negative` cannot trip under pm_first, and stays as it is (operator's decision, 2026-12-18).** Every pair
  locks >= 0 by construction (the Lighter limit is break-even), so losses can only come from held legs and fee
  corrections, which that rule does not count. The daily loss cap ($10) and `unhedged_share` are what see them. A rule
  on the test's total realised P&L was offered and not taken (one held 5-share leg can outweigh 15 pairs).
- Known and left as they are: a Gamma market without `version` is treated as v1 (a wrong guess is refused by the venue
  with nothing open); the held cap is checked before opening, so a day can end about one clip over $10; a partial
  Polymarket fill below Lighter's 5-share minimum is held in full; `pmtest` does not cancel if its POST fails without
  an answer (`placed_orders` then says unknown and `open_orders_after` shows any order).

**After the independent review of 529cc18 (PR #17, PASS with three minor findings; fixed at the operator's request):**
- **Cent amounts.** The Polymarket order's USDC amount (shares x price) must have at most 2 decimals. On a 0.01 tick any
  whole size qualifies. On a 0.001 tick (prices below 0.04 or above 0.96) the clip is raised to the next size that
  qualifies (5 at 0.975 -> 6), at most 20 shares above the minimum, else `skip` reason `pm_amount_precision`. The larger
  clip goes through the same displayed-size, leg-cost and balance checks.
- **Estimated fill cost.** When some of a Polymarket fill's trades could not be read (`cost_est`), the leg is priced at
  its limit (an upper bound) for the Lighter limit and the ledger, so a partly read cost cannot loosen the hedge.
  `pm_fill` logs `cost_est` and `cost_reported`.
- **Funder address.** With env files, a signature type other than 0 (a proxy, Safe or deposit wallet) requires
  `POLY_FUNDER_ADDRESS`; the probe refuses to start without it.
- **Not changed: a frozen Lighter order-book channel on a live socket** (the socket keeps speaking, this market's book
  does not). `lighter_silent` does not catch it. To be judged from the dry run: if `l_rx_ms` stays low while the
  Lighter book's `age_ms` in `persist` records grows to seconds, a per-market check is needed before live.

**After the independent review of 9f5a195 (PR #17, PASS with one minor finding; fixed at the operator's request):**
- **The hedge stays within what was checked.** If Polymarket fills more shares than ordered at a better price, the
  Lighter hedge is sent for at most the checked clip, at no looser a limit than the checked one. The extra shares are
  held to settlement and logged as `unhedged` with `excess: true`; they count against the held cap, not against the
  `unhedged_share` stop rule (the hedge for the checked clip did not miss). Each pair still locks >= 0.
- Known, not changed: a trigger in a window's last seconds can reach Lighter after its market closes, and a refusal
  there halts the test until the operator clears `STOP`.

**After the independent review of 175604c (PR #17, PASS with one minor finding; fixed at the operator's request):**
- **Every Lighter hedge order is announced before it is sent** (`l_intent`, with the same `id` and `attempt` as the
  `l_order` that records its outcome). An announced order with no outcome (a stop cut it off, e.g. a pair still running
  after the 15 s shutdown wait), or with an `ambiguous` outcome, is **unresolved**.
- **A start with any unresolved Lighter order refuses to trade** (`reconcile_fail`, listing id, attempt, market, size
  and limit), and does not record the gap as a held Polymarket leg, because the gap may be a Lighter fill. This no
  longer depends on the Lighter position still being visible on the venue.
- **The operator resolves each one** after checking that market's trades on Lighter:
  `--mode resolve --out /home/ubuntu/lp-arb/live --id ID --attempt N --filled Q [--px P]`. It needs no credentials and
  touches no venue: it appends `l_resolved` and, if Q > 0, the `l_fill` the probe never logged (`resolved_by_operator`).
  The next start then records any remaining gap as held. It refuses an unknown id/attempt, Q above the order's size, a
  missing or impossible price, and a second answer for the same order.
- An estimated Polymarket fill cost on an over-filled order is bounded by checked clip x limit (not shares x limit),
  and the sell-side limit clamp has its own test.

**After the independent review of 5d5a7e1 (PR #17, CHANGES NEEDED: one major finding):**
- **A window with an unresolved Lighter order is not settled** (`settle_deferred`; `settle_stale` skips it): its legs
  stay open until the order is resolved and the probe restarted. Before, a running process could settle it from a
  ledger without the Lighter fill, and the later resolve was lost from the P&L.
- **`--mode resolve` refuses while a probe runs on the folder.** The probe writes `probe.pid` in `--out` while it runs
  and removes it on exit; a file left by a crash (no such process) does not block.
- Held gaps of other windows are still recorded while an order is unresolved; only that order's window waits.
- `--mode check` lists unresolved Lighter orders (`unresolved_lighter_orders`) as problems.
- `--mode resolve --dry-records` answers for an order in the dry log.

**Other changes that came with it:** a keep-alive GET every 2 s keeps the CLOB connection hot (a cold HTTP/2 connection
costs several round trips; two failures in a row rebuild it; while it fails, `skip` reason `pm_http_down`). The kill
switch is `STOP` in the `--out` folder. The unit is `deploy/lp-arb-live.service`, logging to `/home/ubuntu/lp-arb/live`,
so the stop rules do not count November's records. The dry mode's Polymarket fill is still "the quote was in our book
100 ms later", which the November run showed is not a fill model: a dry run tests plumbing and timing, not edge.

**1. Hedge orders are signed for the market's protocol.** Markets created from 2026-12-01 19:00 UTC have Gamma
`version: "v2"` and their orders must be signed for Exchange V3. `py_clob_client_v2` does that when the id is passed as
`position_id`; as `token_id` the venue answers `invalid POLY_1271 signature` (R-D3 self-test, 12-03). The 11-26 probe
sent `token_id`, so today every hedge would have been refused after the Lighter leg had filled.
- Each window's `meta` now carries `pm_v2` (from Gamma) and `pm_sign_check` (the hedge order built and signed, never
  sent). Unknown version, or V2 position ids that differ from the CLOB token ids: the window is not traded
  (`meta_not_ready`). A hedge order that cannot be built: `halt` `pm_sign_reject`.
- `--mode check` reports the market's protocol under `pm_btc15m` and checks the allowance of the exchange the order is
  signed for (`exchange_v3` on a V2 market). From 2026-12-29 15:00 UTC Polymarket rejects orders from wallets with a
  partial pUSD allowance; until then a partial allowance is a note, from then a problem.

**2. A refused hedge order halts.** A Polymarket answer that is a definitive rejection (a 4xx that is not "nothing to
match": signature, allowance, protocol, closed-only) is not retried. The Lighter leg is unwound, then `halt` reason
`pm_rejected`. Before, the probe retried, unwound, and would have done the same on every later trigger.

**3. The Polymarket book must be confirmed by a `/book` snapshot.** Since NEX the public market socket runs hundreds of
ms to seconds behind the engine when the market moves (Dublin 12-15: p90 0.5-1.9 s; Tokyo 12-17: p50
165 ms, p90 7.8 s; the paper trader's 12-14..16 "profits" were measured on that stale book). `GET /book` stays fresh.
- The probe polls `GET /book` for the window's Up token on two keep-alive connections, each every 200 ms, staggered: a
  snapshot about every 100 ms, 10 requests/s (the limit is 1,500 per 10 s). Polls run from 2 s before the window to its end.
- A snapshot replaces the book. Socket events newer than the snapshot (by the venue's timestamps) are replayed on top
  of it; socket events older than the last snapshot are dropped. So a late socket cannot undo a newer snapshot, and a
  delta the socket never delivered is healed by the next snapshot.
- `pm_asof` is the local time the newest snapshot was **requested**. The book holds at least everything the venue had
  at that moment, whatever the venue's timestamp means and whatever the clock offset is.
- A trigger trades only if `pm_asof` is at most `PM_ASOF_MAX_MS` = 500 ms old at the trigger, at +250 ms and at the
  send. Otherwise `skip` reason `pm_unconfirmed` (`at`: `trigger` / `at_250` / `send`). No snapshots (venue down, rate
  limited, network): everything is skipped. This gate is always on and separate from `STALE_GUARD`, which stays `"log"`.
- Every `persist` record has `pm_confirmed`, and `ages.*.pm` gained `asof_ms` and `snap_lag_ms` (receive time of the
  last snapshot minus its venue timestamp). Each `pm_order` has `pm_asof_ms`. The `balance` record (every 60 s) has
  `pm_rest`: snapshots `ok` / `err` / `bad` / `old` (answered out of order, ignored), `ws_ahead`, `ws_dropped`, and p10/p50/p90 of the round trip (`rtt_ms`) and
  of `lag_ms`.
- Where it matters: the bound counts the whole round trip. From Tokyo a `/book` round trip is expected around 200-300
  ms, so most snapshots are 200-400 ms "old" by this measure; from Dublin tens of ms. **Read `pm_rest.rtt_ms` in the dry
  run before going live.** If the p90 is near 500, most triggers will be `pm_unconfirmed` and the probe belongs in Dublin.
- Not verified from here: the fields of the `/book` response (`timestamp` in ms as a string, `bids`/`asks` as
  price/size lists, optional `asset_id`). A different shape shows as `pm_rest.bad` or `err` and nothing trades.

**4. The Polymarket wallet can come from env files.** With `LPARB_PM_ENV_FILES` set (colon-separated paths, a later
file wins) the probe reads `POLY_PK` (or `PK`), `POLY_FUNDER_ADDRESS`, `POLY_SIG_TYPE` and, if all three are there,
`CLOB_API_KEY` / `CLOB_API_SECRET` / `CLOB_API_PASSPHRASE` from those files and reads only the three Lighter
parameters from SSM. Nothing else in the files enters the process; every value is registered with the redactor. A
missing file or key is an error, never a fallback to the SSM wallet. The unit file sets it to Octopus's two env files.
- With `CLOB_API_*` present the existing API key is used and nothing is derived or created on that account
  (`pm_client.api_creds: "provided"`).
- **Sharing the wallet.** The start-up reconcile refuses to trade if the wallet has any open order, or a position in a
  BTC 15m market that the probe's log does not know. Positions in other markets are warnings. Octopus must stay
  stopped while the probe runs (an Octopus order on the wallet does not stop a running probe, but the next start
  would refuse). poly-maker trades BTC 15m: it must not run on this wallet at the same time.
- The probe's limits are in dollars, not a share of the wallet: $10 a leg, $30 open on Polymarket, $10 loss a day.
- `LPARB_SSM_REGION` overrides the SSM region (default `ap-northeast-1`), for a box elsewhere.

**New mode: `--mode pmtest`.** Places **one** post-only BUY of 5 shares at 1c ($0.05) on the current window's Up token,
waits until it is listed, cancels it, and checks nothing is left. It is the only way to prove this wallet's signature
type and V3 signing on this market before a hedge depends on it. It refuses if the wallet already has an open order.
It writes no log. If the 1c bid is hit before the cancel (possible only when Up trades at 1c), it says so: that
position is not in the probe's log and would block a live start until the window settles.

**What did not change:** the trigger, clip size and dollar limits, the ledger, redaction, the pins (Stat_Arb @b7ef8d3,
rd3_live.py @5c81bb8: the functions used are identical at the head of `research/rd3-live`), SDK versions.

**Venue facts since 11-26 that the older sections below get wrong:**
- Protocol V2 winners are paid to cash within about a minute of the window end. `redeem_due` is still logged but the
  "claim in the UI or run out of cash" warning no longer applies to V2 markets.
- The taker hold on crypto markets is 150 ms, 100 ms from 2026-12-18 15:00-16:00 UTC. A FAK takes about 190 ms from
  Dublin (R-D3, 12-15), more from Tokyo.
- `associate_trades` is deprecated on order responses (12-14): the `fees` record may be empty, and a fill resolved by
  polling is costed at the limit price (`cost_est`), which overstates the cost.
- The `hash` field of market messages becomes an empty string on 2026-12-29. The probe does not use it.

**Unit and folders for this test:** `deploy/lp-arb-live.service`; code in `/home/ubuntu/lp-arb/live-code` (a worktree at
the reviewed commit); log and `STOP` in `/home/ubuntu/lp-arb/live`; dry logs in `/home/ubuntu/lp-arb/probe-dry` unless
`--out` says otherwise.

**Order of work before live:** `--mode dry` for at least an hour (read `pm_rest`, the share of `pm_unconfirmed`, and
`late_ms` on `check` records) -> `--mode check` -> `--mode pmtest` -> live. Commands are in the runbook below.

## How it works

`Probe` subclasses `paper.Paper` (the `lp-arb-paper` trader). Discovery, both websockets, the trigger (`evaluate`),
the +100/+300/+500 ms quote checks (`check`, `lquote_there`) and the cool-downs are the paper's own methods, not
copies (a test asserts `Probe.evaluate is Paper.evaluate`, and a replay of the 11-25 paper log fires the same 153
trigger ids). The probe adds one check and hooks one moment.

**Persistence (+250 ms, added 2026-11-26).** Each paper `trigger` record schedules `Probe.persist_check` 250 ms
later. It re-prices the pair from the current best quotes with the trigger's own after-fee formula
(`pair_edge`, the same expression as `paper.evaluate`). It logs a `persist` record for every trigger. If the edge is
now < 4c (`PERSIST_MIN_EDGE`), or either book is invalid, it also logs `skip` reason `not_persistent`, and the
trigger is not traded even if the +500 ms check says the quote is still displayed. A trigger that reaches +500 ms
with no verdict is skipped `persist_unchecked` (fail closed). The paper's checks and cool-downs are not changed, so
trigger ids are unchanged. Replay of 11-25: `lp_arb/probe_persist_replay.py` (see the Tokyo report).

**Stale books (same two moments; log-only by default).** At the trigger (in the `trigger` log hook) and again
at +250 ms the probe measures, per venue: `age_ms` = local now − exchange timestamp of the book's last update,
`lag_ms` = local receive time of that update − its exchange timestamp, and `since_recv_ms`. Polymarket `age_ms` or
`lag_ms` > 300 ms (`STALE_PM_MS`) → `stale_pm`; Lighter > 100 ms (`STALE_L_MS`) → `stale_lighter`. A book with no
exchange timestamp yet is stale. Every `persist` record carries `ages.trigger`, `ages.at_250`, the reason (`stale`,
null if fresh) and `stale_guard`, so the thresholds can be judged from the log.
`STALE_GUARD` at the top of `probe.py` decides what happens next:
- `"log"` (**default**): nothing more; a stale trigger still goes on to the 4¢ check and can trade.
- `"skip"`: the trigger is skipped with `skip` reason `stale_pm` / `stale_lighter`, checked before the edge. The skip
  carries `at` (`trigger` / `at_250`), both age snapshots and the limits. Note that
`age_ms` ≥ `lag_ms` by construction, and Polymarket sends only on change, so a quiet but correct book also counts as
stale under this rule (see the Tokyo report §10 for how much this drops on 11-25).

The hooked moment is the +500 ms check that the paper counts as its Lighter fill. At that moment:

1. **Gates**, in order: not persistent, or stale with `STALE_GUARD = "skip"` (already logged at +250 ms) → halted → reconcile failed → kill switch → daily loss cap → an execution already open → no
   +250 ms verdict → venue metadata missing → quote gone. A blocked trigger is logged as `skip` with the reason.
2. **Size**: q = max(5, Lighter `min_base_amount`, Polymarket `min_order_size`, ⌈$1 / hedge ask⌉), whole shares.
   Whole shares fit both size steps (Lighter 0.0001, Polymarket 0.01) and keep Polymarket BUY amounts at ≤ 2 decimals.
   Skip if q > Lighter displayed size, either leg > $10, open cost over its cap, or the tracked free balance is short.
3. **Lighter IOC** limit at the trigger's Lighter price, size q. Side a buys Up; side b sells Up (= buys Down). The
   order carries the **nil expiry** (0) that a limit IOC requires; Stat_Arb's `place_order` passes the 28-day default,
   which the signer rejects (`OrderExpiry is invalid`), so the probe sends IOCs itself (`ioc_order_args`). The probe polls
   the authoritative order status (`account_orders`) for ≤ 3 s. No terminal status → `halt`.
4. **Polymarket FAK BUY** of the complementary token (side a: Down, side b: Up), f = filled shares, worst price
   min(0.99, ask + 0.03). If short, it retries at the fresh ask + 0.03, up to 3 more times within 2 s.
5. **Unwind**: any remainder still unhedged goes back on Lighter as an IOC at the best price ∓ 5¢ (it fills at book
   prices). Then `unhedged` is logged with the loss. A remainder below Lighter's 5-share minimum cannot be sent; it is
   held to settlement and logged (`residual_held`).
6. **Settlement**: after the paper's own settle (both venues' outcomes), the probe logs `probe_settle` (payout, cost,
   P&L), `lighter_settled` (live: the position is gone from the account) and `redeem_due` for Polymarket winners.

An ambiguous order on either venue sets `halt`: no further trades until a restart and a human look at the accounts.
The probe never blind-unwinds a leg it is unsure about.

**Deterministic local rejections halt at the first occurrence (2026-11-26).** An order rejected before it reached a
venue would be rejected the same way on every later trigger. Three cases, each a `halt` with the venue's text in `error`;
later triggers are then logged as `skip` reason `halted`:

| case | trigger | what happens |
|---|---|---|
| Lighter order rejected with no tx hash, and the reason matches the signer's validation errors (`LOCAL_REJECT_RE`, e.g. "MarketIndex is not valid", "OrderExpiry is invalid") or Stat_Arb's local checks | entry IOC | `halt` reason `lighter_local_reject`; nothing is open |
| the same on an unwind IOC | unwind | `unhedged` logged (residual held), then `lighter_local_reject` |
| Polymarket order that fails while being built or signed (before sending) | hedge | no retries; the Lighter leg is unwound, then `halt` reason `pm_local_reject` |
| sign-only preflight of each window's market fails (live) | window start | `halt` reason `lighter_sign_reject` before any trigger can fire |

Venue rejections (an HTTP error with a code, e.g. not enough margin) are not deterministic and do not halt.

**Sign-only preflight.** At every window's start in live mode, the probe signs, with the real key, the exact IOC it
would send on that market (buy 5 sh @0.50, nil expiry, explicit nonce 0) and discards it; nothing is submitted. The
result is in `meta.sign_check` (`ok` or the error). `--mode check` runs the same step on the current market.

Dry mode (`--mode dry`, the default) runs the same code with simulated venues. The Lighter IOC meets the live book
150 ms after sending; the Polymarket FAK meets it 100 ms after sending. No credentials are loaded, SSM is never
called, and no SDK is imported. Dry logs go to `~/lp-arb/probe-dry` and carry `mode: dry`, so they can never enter
the live ledger.

## Limits (constants at the top of `lp_arb/probe.py`)

| limit | value |
|---|---|
| realised loss per UTC day | $10 → open nothing until 00:00 UTC (logging continues) |
| open cost, Polymarket | $30 (price + fee of unsettled shares) |
| open cost, Lighter | $40 (locked collateral + fee of unsettled shares) |
| either leg of one pair | $10 |
| executions at a time | 1 (no new pair while a leg is unhedged) |
| kill switch | `STOP` in the `--out` folder (`/home/ubuntu/lp-arb/live/STOP` for the 2026-12-18 test) exists → open nothing; a pair in progress is finished. A `halt` creates it |
| hedge chase | ask + 3¢, cap 0.99, 1 + 3 attempts within 2 s |
| persistence | edge after fees ≥ 4¢ at +250 ms, else `not_persistent` |
| Polymarket book confirmed | a `/book` snapshot requested ≤ 500 ms ago at the trigger, at +250 ms and at the send, else `pm_unconfirmed` (always enforced) |
| refused Polymarket order | `halt` `pm_rejected` (pm_first: nothing else was sent) |
| Polymarket shares left unhedged (pm_first) | held to settlement; $10 of cost per UTC day, then `held_cap` |
| the test's stop rules (pm_first) | `fill_rate`, `pairs_negative`, `unhedged_share`: see "2026-12-18" |
| stale book | PM age or lag ≤ 300 ms, Lighter ≤ 100 ms, at the trigger and at +250 ms; **logged only** (`STALE_GUARD = "log"`); `"skip"` makes it a `stale_pm` / `stale_lighter` skip |

"Realised" counts these when they happen:

- each hedged pair's locked P&L, at hedge time;
- unwind losses;
- the residual difference at settlement.

The ledger (open legs, open cost, today's realised P&L) is rebuilt at start from the probe's own log records, so the
limits survive a restart.

## Lighter: what a sell of a binary locks (answer)

**A sell at price P locks (1 − P) per share. A buy locks P.** Lighter's binary options are fully collateralised in
USDC, with no leverage, funding or liquidation. The book is quoted in the Up price. `isAsk=1` (sell) is a Down order,
and the resting reserve is `(1 − P) × size` for sells and `P × size` for buys. Opposite-side shares offset the
requirement. IOC and market orders are funded at fill time. Sources:
docs.lighter.xyz/developers/binary-options/trading-and-fees.md and …/positions-and-settlement.md (read 2026-11-25).

The balance check uses those numbers: side a needs q·P + fee, side b needs q·(1 − P) + fee on Lighter.

Other Lighter facts the code depends on:

- **Fees:** taker fee = 1% × P(1 − P) per share (`fl()` in paper.py); makers pay nothing.
- **Order rules:** `reduceOnly` must be 0, and no trigger orders are allowed. An IOC limit is allowed. The price must
  be strictly between 0 and 1.00. Orders are rejected outside the window `start_timestamp`..`end_timestamp`.
- **Settlement:** automatic to the USDC balance. There is no claim step, and settlement trades carry no fee. If no
  outcome can be determined, both sides settle at 0.50.
- **Market config:** comes from `orderBooks?market_id=…` (`min_base_amount` 5, size decimals 4, price decimals 2).
  The default `orderBooks` listing has **no** binary markets, so the probe adds each window's market by id.
- **Positions:** binary positions are **not** in `/account` `positions`. They come back as `bo_positions`
  `[{market_id, sign (1 Up / −1 Down), size, avg_entry_price, entry_quote}]` (checked on a public account,
  2026-11-25). lighter-sdk 1.1.8 models the field (`DetailedAccount.bo_positions`); 1.1.2 left it in
  `additional_properties`. The probe reads both (`account_positions`): on 1.1.8 the old path alone would return nothing
  and the reconcile would be blind.
  Reconcile and `lighter_settled` key Lighter positions by market id. A position the log does not know is a
  blocking problem only in a BTC 15m market (symbol `BTC-UPDOWN-15M-*`, looked up by id; unknown → blocking); perps and
  other markets are warnings (see "Reconcile scope").
- **Rate limits:** a standard account gets 60 REST requests per rolling minute, `sendTx` included, limited per IP and
  per L1 address. Going over returns 429 with a 60 s firewall cooldown. One probe order costs 1 `sendTx` plus at most
  12 status polls (every 250 ms for ≤ 3 s). Public reads (`orderBooks`, `account`, `recentTrades`) count against the
  box's **IP** limit, which is shared with lp-arb-paper, xsmom, ladder and the recorders. A 429 during the fill poll
  ends as an ambiguous leg → `halt`, which is safe but stops the probe.
- **Fees as charged, and in the P&L (2026-11-26).** The market reports `taker_fee: "0.0000"` with
  `is_taker_fee_enabled: true`, so the market field is not the fee. Each trade carries an integer `taker_fee` /
  `maker_fee`: per Lighter's docs (docs.lighter.xyz, binary options › trading and fees) the **effective rate in fee
  ticks, 1e6 = 100%**, and the fee is `0.01 × bo_fee_rate × size × P × (1 − P)` (Up/Down: taker 1%, maker 0%;
  `bo_fee_rate` = the account's binary-options volume × LIT-staking tier, 1 by default; from `accountLimits`). So
  fee = rate × `usd_amount` / 1e6; the docs' example is 4900 at 0.51 = $0.2499 on 100 sh. Public trades agree: the rate
  does not scale with size and is ≈ 10000 × (1 − p) × bo_fee_rate (observed 7,650–10,000 × (1 − p) across takers).
  At `bo_fee_rate = 1` the charged fee equals the probe's model 0.01·p(1−p). How the probe uses it:
  - When a Lighter IOC fills (entry or unwind), P&L is booked at the model fee; no venue call is made on the hot path.
  - 5, 10 and 20 s later the probe looks up the order's own trades: the account's trades (authenticated), else the
    public `recentTrades`, matched on our client order id, as taker or maker.
  - It then logs `l_fee` with `fee_model_usd`, `fee_charged_usd`, the raw per-trade rates and
    `realised_usd = model − charged`. The ledger books that as realised, and settlement nets it out (the leg cost rises
    and the locked amount falls by the same), so the day's P&L carries the **charged** fee, counted once.
  - If the trades are not found, or the charged fee is more than 5× the model (+1¢), the model stays and the record
    says so (`applied: false`).
  - Polymarket's charged `fee_rate_bps` is still logged (`fees`) but not booked; its P&L stays on the model.

## Polymarket: redemption (answer)

There is **no redeem implementation on this box** to reuse:

- Octopus only tracks other wallets' REDEEM events.
- rd3_live says "claim in the UI".
- poly-maker's `stop_all_positions` says "redeem manually".

The probe therefore logs `redeem_due` in two ways:

- per settled window, for its own winning Polymarket shares;
- live only, a sweep of all redeemable positions on the account (Data API v2 `/v2/positions?user=<funder>`, see below) at
  every window.

**Positions source (2026-11-26).** Data API v1 `/positions` was retired on 2026-11-02 and returns HTTP 410
(`{"error":"Data API v1 has been retired"}`). Both the reconcile and check mode use
`GET https://data-api.polymarket.com/v2/positions` with:
- `user=<funder>&limit=500&filter_type=TOKENS&filter_amount=0`. v2 replaced `sizeThreshold` with
  `filter_type`/`filter_amount`, whose default floor is 0.1 sh; 0 keeps dust. If the API ever rejects
  `filter_amount=0` (a 400 naming the filter), the probe retries without the filter and says so in the warnings.
- Cursor pagination: `pagination.has_more` / `next_cursor`, each cursor request keeping the `user` anchor, at most 20
  pages. A repeated or missing cursor raises an error.
- `status` defaults to OPEN, which includes settled but unredeemed winners.

Rows are snake_case (`token_id`, `condition_id`, `current_size`, `slug`, `outcome`, `redeemable`, `current_value`) and
are normalised to `{token, condition, size, slug, title, outcome, redeemable, value, status}`.

**Claim them in the Polymarket UI.** Unclaimed winners are not cash. With ~$40 on Polymarket and ~$4 per 5-share
hedge, PM cash runs short after about 10 pairs unless claimed; the probe then skips with `pm_balance`.

## Reused code and versions

| piece | from | how |
|---|---|---|
| Lighter signing, orders, status | `Stat_Arb/statarb/exchange/lighter_client.py` @b7ef8d3 (the client Stat_Arb runs live) | subclassed (`add_market`, `snapshot`, `active_orders`, `order_raw`), hash-pinned |
| Polymarket client setup, FAK parsing | `rd3-repo/research/rd3_live/rd3_live.py` @5c81bb8 (R-D3 live taker run) | `make_client`, `parse_post`, `classify_api_error`, `resolve_fill`, `fill_within_order`, `cash`; hash-pinned |
| trigger, checks, books, sockets, log files | `lp_arb/paper.py` | subclassed |

`lighter-sdk` **1.1.8** @56b3537 (2026-10-19), in the probe venv only; Stat_Arb, xsmom and ladder stay on 1.1.2 @fd4ee25.
1.1.2's signer (lighter-go 7b5bba93, 2026-08-19) has an `int16` market index and accepts only perps 0–254 and spot
2048–4094, so every binary-option order (ids ≈ 12,800 and rising ~480/day) is rejected locally: "MarketIndex is not
valid". That is what the first live run hit (3 orders, no tx, 1–25 ms). lighter-go #93 (2026-10-12) widened the index to
`int64` (≤ 2⁴⁸ − 1); lighter-python v1.1.7 shipped that signer and v1.1.8 (signer eb70ce6a) added the binary-options
models (`bo_positions`, order fields). Lighter's docs: "use lighter-sdk 1.1.8 or newer". Live and check mode refuse any
other lighter-sdk version or commit (`verify_pins`).

Stat_Arb's `place_order` is reused for everything except the IOC, which the probe builds itself with the nil expiry.
Stat_Arb's own Lighter IOC path (`execution.py`, `OrderType.IOC`) passes the 28-day default expiry and would be
rejected by any signer version with `OrderExpiry is invalid`; that is outside this repo and was not changed.

`py_clob_client_v2` **1.2.2**, the newest release (2026-11-12). rd3 used 1.2.0 and Octopus live uses 1.1.0. The only
difference between 1.2.0 and 1.2.2 is the `exchange_v3` contract address: 1.2.0 has `0x9fE6…`, and 1.2.2 has
`0xe3333700…`, the V3 exchange Octopus sees on-chain. The CLOB's `/version` answers 2 today, so all three versions
sign against the v2 exchange now. 1.2.0 would sign v3 orders against the wrong contract once the CLOB moves to v3.

In live mode the probe refuses to start if any reused file's sha256 differs from the pinned one, or if the CLOB client
is not 1.2.2. It also logs the CLOB's order version at start (`probe_start.pm_clob_version`).

## Reconcile scope (2026-11-26)

At a live start, and in `--mode check`, both accounts are compared with the probe's log:

| found on the venue, not in the probe's log | result |
|---|---|
| position in a **BTC 15m up/down** market (PM slug `btc-updown-15m-*`, Lighter symbol `BTC-UPDOWN-15M-*`) | **problem**: `reconcile_fail`, the probe will not trade |
| Polymarket BTC 15m position in a window that ended by 2026-11-21 00:00 UTC (`BTC15M_EXEMPT_BEFORE`, fixed; slug exactly `btc-updown-15m-<start ts>`, any case, ts on a 15-minute boundary) and that no record in the probe's own log names | **warning** ("window ended before 2026-11-21: not blocking") |
| position whose market cannot be identified (no slug / symbol lookup failed) | **problem** (fail closed) |
| position in any other market (other assets, 5m markets, perps, non-crypto) | **warning** only, logged in `reconcile.warnings` |
| a probe position whose size differs from the log | problem |
| any open order on either venue | problem (the probe only sends IOC / FAK) |

Old windows (2026-12-18): the Octopus wallet holds 179 BTC 15m positions from 2026-07-10 to 2026-11-20 (settled
losers and unclaimed winners stay listed as open), which blocked `--mode check` on Dublin. The exemption is a fixed date,
not a grace period, so it depends on no clock, and it sits just after the newest leftover (window ended 2026-11-20
15:30 UTC): any BTC 15m position in a window from 2026-11-21 on blocks exactly as before, whoever made it. A window named by any of the probe's own records (for example a first leg whose outcome was
ambiguous, which never reaches the ledger's token list) is never exempt. The PM slug test now ignores case.

## Dublin unit (2026-12-18)

`deploy/lp-arb-live-dublin.service` is `lp-arb-live.service` with the wallet read from one file,
`/home/ubuntu/lp-arb/pm-wallet.env` (mode 600), and `LPARB_SSM_REGION=ap-northeast-1` (Lighter keys stay in Tokyo's
SSM; the Dublin instance role `lparb-dublin-ec2` may read `/lparb/probe/lighter/*` and decrypt them). It is installed as
`/etc/systemd/system/lp-arb-live.service`, so the unit name in the runbook is the same; the runbook gives the Dublin
commands for steps 0, 0c and 1. The Dublin role cannot read `/lparb/probe/polymarket/*`: always pass the
`LPARB_PM_ENV_FILES` prefix shown.

The wallet file. On Tokyo, Octopus's wallet is what its two env files give when read in order,
`/home/ubuntu/up_down_research/copypants/.env` then `/home/ubuntu/.env`, the later file winning for each key. Copy the
winning value of each key into `/home/ubuntu/lp-arb/pm-wallet.env` as `KEY=value` lines: `POLY_PK` (or `PK` if
`POLY_PK` is not set anywhere; write only one of the two, since the probe prefers `POLY_PK`), `POLY_FUNDER_ADDRESS`,
`POLY_SIG_TYPE`, and any `CLOB_API_KEY` / `CLOB_API_SECRET` / `CLOB_API_PASSPHRASE` (optional; without them the
probe derives the API key). Then on Dublin:

```
chmod 600 /home/ubuntu/lp-arb/pm-wallet.env && sudo chown ubuntu:ubuntu /home/ubuntu/lp-arb/pm-wallet.env
```

The step-0 output redacts the key and funder, so check the copy by fingerprint instead. Run on Tokyo:

```
cd /home/ubuntu/lp-arb/live-code && /home/ubuntu/lp-arb/probe-venv/bin/python -c "import hashlib,lp_arb.probe as R; e=R.read_env_keys(['/home/ubuntu/up_down_research/copypants/.env','/home/ubuntu/.env']); print(hashlib.sha256('|'.join([e.get('POLY_PK') or e.get('PK') or '', e.get('POLY_FUNDER_ADDRESS') or '', e.get('POLY_SIG_TYPE') or '']).encode()).hexdigest()[:16])"
```

and on Dublin:

```
cd /home/ubuntu/lp-arb/live-code && /home/ubuntu/lp-arb/probe-venv/bin/python -c "import hashlib,lp_arb.probe as R; e=R.read_env_keys(['/home/ubuntu/lp-arb/pm-wallet.env']); print(hashlib.sha256('|'.join([e.get('POLY_PK') or e.get('PK') or '', e.get('POLY_FUNDER_ADDRESS') or '', e.get('POLY_SIG_TYPE') or '']).encode()).hexdigest()[:16])"
```

The two 16-character fingerprints must be identical. They show no key material.

## Polymarket API credentials

`rd3_live.make_client` (pinned) calls the library's `create_or_derive_api_key`, which tries **create** first. Once a
key exists, that logs `Could not create api key` (400) on every start. The probe wraps that one call (`derive_first`)
for the duration of `make_client`: it **derives** the existing key first and creates one only if deriving fails.
`--mode check` reports which happened (`pm_client.api_creds`: `derived` / `created`).

## Shutdown

`main` closes both venues on every exit path, including errors and a failed start:
- Lighter: both aiohttp sessions (Stat_Arb's ApiClient and the SignerClient's own), then its IO loop.
- Polymarket: the httpx client.

This removes the `Unclosed client session` warnings.

## Secrets

On Dublin the Polymarket values come from a file and only the 3 Lighter parameters are read, with role
`lparb-dublin-ec2` (see "Dublin unit"). On Tokyo:

At start, live mode reads 6 SSM parameters (ap-northeast-1, instance role `donchian-ec2-role`) with one
`get_parameters` call:

- `/lparb/probe/lighter/{ACCOUNT_INDEX, API_KEY_INDEX, API_KEY_PRIVATE_KEY}`
- `/lparb/probe/polymarket/{PRIVATE_KEY, FUNDER, SIGNATURE_TYPE}`

Values stay in memory, and the dict is cleared once both clients are built. Every value of ≥ 4 characters is
registered with the redactor, along with the derived Polymarket API key, secret and passphrase. The redactor scrubs
these places:

- every log record, both string and numeric fields;
- tracebacks (`sys.excepthook`);
- everything on stdout/stderr, and therefore the journal.

Keys named `signature`, `tx_info` and similar are dropped, and any 0x-hex blob of signature length or longer is
replaced with `[SIG]`.

`API_KEY_INDEX` and `SIGNATURE_TYPE` are 1–3 digit selectors. They are not redacted, because redacting "2" would
corrupt every number; they are never logged on purpose.

## Venv (one-off, already built on Tokyo)

```
python3 -m venv /home/ubuntu/lp-arb/probe-venv
/home/ubuntu/lp-arb/probe-venv/bin/pip install -r /home/ubuntu/lp-arb/probe-code/deploy/probe-requirements.txt
cd /home/ubuntu/lp-arb/probe-code && /home/ubuntu/lp-arb/probe-venv/bin/python -m pytest lp_arb/tests -q -p no:cacheprovider --rootdir lp_arb/tests -c /dev/null
```

The unit runs this venv's Python, not `/usr/bin/python3`, because the system Python has neither SDK.

## Operator runbook

**These steps are for the 2026-12-18 test:** unit `lp-arb-live`, code in `/home/ubuntu/lp-arb/live-code`, log and kill switch in
`/home/ubuntu/lp-arb/live`. (November's probe used `lp-arb-probe`, `probe-code` and `~/lp-arb/probe`; its unit file is still in
`deploy/` and is not the one to start.) `probe_vs_paper.py` and step 3's per-trigger sequence describe November's Lighter-first
flow; under pm_first a trade reads `trigger` -> `pm_order` (`leg: first`) -> `pm_fill` -> `l_order` (`purpose: hedge`) -> `l_fill` -> `pair`
or `unhedged`.

Before the first start, check these:

- `/home/ubuntu/lp-arb/live/` is empty or absent before the first live start: no `.jsonl` (the stop rules count every
  live record in it) and no `STOP`. Dry logs live in `probe-dry`.
- The Lighter sub-account holds no positions or open orders. The Polymarket wallet (the Octopus wallet) holds no open
  order and no BTC 15m position in a window from 2026-11-21 on; older BTC 15m windows and other markets are warnings
  (see "Reconcile scope"). Octopus and poly-maker are not trading on it.
  The probe refuses to trade otherwise (`reconcile_fail`).
- `lp-arb-paper` is not needed (it is stopped; `probe_vs_paper.py` compared with it in November).

0. Account check (read-only; loads SSM exactly as live does, places and cancels nothing, writes no log):

   ```
   cd /home/ubuntu/lp-arb/live-code && /home/ubuntu/lp-arb/probe-venv/bin/python lp_arb/probe.py --mode check --out /home/ubuntu/lp-arb/live; echo exit=$?
   ```

   On Dublin:

   ```
   cd /home/ubuntu/lp-arb/live-code && LPARB_PM_ENV_FILES=/home/ubuntu/lp-arb/pm-wallet.env LPARB_SSM_REGION=ap-northeast-1 /home/ubuntu/lp-arb/probe-venv/bin/python lp_arb/probe.py --mode check --out /home/ubuntu/lp-arb/live; echo exit=$?
   ```

   It prints one JSON document; `exit=0` means `ok: true`, `exit=1` lists `problems`. It refuses before reading any
   secret if a pinned reused file changed (as live does). Read:

   - `lighter.account`: `account_type`, `account_trading_mode` (0 classic, 1 unified), `status` (raw codes),
     `user_tier_name` (Standard / Premium), fee ticks; `lighter.balance`, `collateral`, `positions` (binary positions by
     market id from `bo_positions`), `open_orders`. Positions and open orders must be empty.
   - `lighter_btc15m`: the current window's market, `status` (`active`), `market_type` (`binary_options`), and
     `checks` (market active, the signer client registered the market, account read, authenticated read, balance ≥ one
     $10 leg, `signs_ioc`). `sign_check` signs, with the real key, the exact IOC the probe would send on the current
     market and discards it (`submitted: false`); `ok: false` with the signer's error means live orders would be rejected. `verdict: yes_by_api` means every API-side check passed. **Lighter has no per-account binary permission
     endpoint: only the first live order proves the account may trade it.**
   - `pm_client`: installed `py_clob_client_v2` (must be 1.2.2) and the CLOB's `/version`.
   - `pm`: cash `balance`; `allowance` to the exchange contract a BUY is signed for (v2 non-neg-risk → `exchange_v2`,
     v3 → `exchange_v3`), `ok` if ≥ $30 or unlimited; `allowances_raw` for every spender; `closed_only` (must be
     false); `open_orders` (must be empty), `positions` (on the Octopus wallet this lists its old positions: BTC 15m windows
     before 2026-11-21 and other markets are expected and appear under `reconcile.warnings`; only `reconcile.problems`
     blocks).
   - `reconcile`: what the live start-up reconcile would say against the folder given by `--out` (`/home/ubuntu/lp-arb/live` for this test) (must be `ok: true`); positions
     in other markets appear under `warnings` and do not block (see "Reconcile scope").
   - `pm_client.api_creds` should read `derived` (an existing key was reused).

   The key, funder and account index are registered with the redactor before anything is printed; they appear as
   `[REDACTED]` if a venue echoes them.

   Since 2026-12-18 also read `pm_btc15m` (`protocol`, `sign_check.ok`), and `pm.allowance.spender` must be
   `exchange_v3` on a V2 market. `pm_client.api_creds` reads `provided` when the env files carry an API key.

0b. Dry run on live data, no credentials (at least an hour; see "2026-12-18" for what to read):

   ```
   cd /home/ubuntu/lp-arb/live-code && /home/ubuntu/lp-arb/probe-venv/bin/python lp_arb/probe.py --mode dry --minutes 60
   ```

0c. Polymarket order self-test (one post-only 1c bid of 5 shares, then cancelled; `exit=0` and `"ok": true`):

   ```
   cd /home/ubuntu/lp-arb/live-code && LPARB_PM_ENV_FILES=/home/ubuntu/up_down_research/copypants/.env:/home/ubuntu/.env /home/ubuntu/lp-arb/probe-venv/bin/python lp_arb/probe.py --mode pmtest; echo exit=$?
   ```

   On Dublin:

   ```
   cd /home/ubuntu/lp-arb/live-code && LPARB_PM_ENV_FILES=/home/ubuntu/lp-arb/pm-wallet.env LPARB_SSM_REGION=ap-northeast-1 /home/ubuntu/lp-arb/probe-venv/bin/python lp_arb/probe.py --mode pmtest; echo exit=$?
   ```

   Run step 0 with the same `LPARB_PM_ENV_FILES` prefix, or it checks the SSM wallet, not the Octopus one.

1. Install the unit:

   ```
   sudo cp /home/ubuntu/lp-arb/live-code/deploy/lp-arb-live.service /etc/systemd/system/ && sudo systemctl daemon-reload
   ```

   On Dublin:

   ```
   sudo cp /home/ubuntu/lp-arb/live-code/deploy/lp-arb-live-dublin.service /etc/systemd/system/lp-arb-live.service && sudo systemctl daemon-reload
   ```

2. Start it:

   ```
   sudo systemctl start lp-arb-live
   ```

   Do **not** `enable` it until the first day has been reviewed.

3. Watch the first hour:

   ```
   journalctl -u lp-arb-live -f                      # should be quiet; any traceback = stop
   tail -f /home/ubuntu/lp-arb/live/$(date -u +%F).jsonl | grep -vE '"kind":"(health|check)"'
   ```

   - `probe_start` should show `pm_clob_version` 2, and `reconcile` should show `"ok":true`. `reconcile_fail` means
     it will not trade: read `problems`.
   - The first `balance` (within a minute) should show `lighter` ≈ $50, `pm` ≈ $40, open costs 0, `lighter_positions`
     `{}`.
   - After the first `l_fill`, the next `balance.lighter_positions` must show that window's symbol (±q). **If it stays
     `{}`, binary positions are not in `/account` positions, and the reconcile is blind: stop and report.**
   - Per trigger: `trigger` → `persist` (+250 ms) → `check` ×3 → `skip` (reason) or `l_order` → `l_fill` → `pm_order`/`pm_fill` → `pair`.
     A `pm_order` with `status: rejected` that reads "version" or "invalid signature" means the CLOB client is out of
     date: stop.
   - With the default `STALE_GUARD = "log"`, staleness is not a skip. Expect most `persist` records to show
     `stale: "stale_pm"` (on 11-25, 24 of the 53 edge survivors were stale at the trigger alone); those triggers still
     trade. If **every** trigger is stale, look at `persist.ages.*.pm.lag_ms`: a lag that never drops below 300 ms is
     the box's feed or clock (check the `timedatectl`/chrony offset), not the market.
   - Each window's `meta` should show `sign_check: "ok"`. Anything else is followed by `halt` `lighter_sign_reject`.
   - `unhedged`, `halt` or `error` records: look at each one.
   - After each window (~6–8 min after its end): `paper_settle` (simulated), `probe_settle`, `lighter_settled`
     (`position_gone: true`), and `redeem_due` for Polymarket winners. Claim those in the UI.

4. Stop it:

   ```
   touch /home/ubuntu/lp-arb/live/STOP                         # open nothing new; a hedge in progress finishes
   sudo systemctl stop lp-arb-live                  # SIGTERM: waits <= 15 s for a hedge in progress
   ```

   Remove `/home/ubuntu/lp-arb/live/STOP` before the next start, or the probe will run but skip every trigger. **A `halt`
   creates this file too** (so an automatic restart cannot trade on): remove it only after comparing both accounts with
   the log.

   **Stopping cleanly:** touch `STOP` first, wait until the log shows no pair in progress (the last `pm_fill` has its
   `pair` or `unhedged` record), then `systemctl stop`. If a start refuses with "Lighter hedge order with no known
   outcome", **stop the service first** (`sudo systemctl stop lp-arb-live`; resolve refuses while the probe runs), look
   up that order's trades on Lighter (market and limit are in the message) and run, per order:

   ```
   cd /home/ubuntu/lp-arb/live-code && /home/ubuntu/lp-arb/probe-venv/bin/python lp_arb/probe.py --mode resolve --out /home/ubuntu/lp-arb/live --id ID --attempt N --filled Q --px P
   ```

   (`--filled 0` and no `--px` if it did not fill.) Then start the service again.

After a `halt` or `reconcile_fail`, compare both accounts with the log by hand. Close or claim anything left over,
then restart. The ledger is rebuilt from the log, so a position the probe opened and logged is not "foreign".

Summary of a run against the paper trader:

```
python3 lp_arb/probe_summary.py --probe /home/ubuntu/lp-arb/live --paper ~/lp-arb/paper
python3 lp_arb/probe_vs_paper.py --day $(date -u +%F)        # per day, live records only (--mode dry for probe-dry)
```

`probe_vs_paper.py` joins the probe's and the paper's day logs by trigger id (then by window, side and ≤ 250 ms, since
the two processes see the books on separate sockets), within the probe's uptime, and reports: triggers in both /
probe-only / paper-only; probe skips by reason; Lighter IOC fill rate live vs the paper's +500 ms "displayed" on the
same triggers; per pair live vs paper c/share, Lighter fill slippage vs the trigger price, Polymarket hedge slippage vs
the trigger price and vs the ask when the FAK was sent, fees modelled vs charged; every `unhedged`/`unwind` with its
cost; halts. The Lighter fee charged comes from the probe's `l_fee` records. The probe log's simulated paper records
(`paper_hedge`, `paper_settle`, `sim: true`; `hedge`/`settle` in logs before 2026-11-26) are excluded and counted
(`sim_records_excluded`); the paper side comes only from the paper trader's own log.

## Record kinds

The paper trader's records keep their kinds and ids, except its two simulated P&L records, which are renamed in the
probe log so they cannot be read as trades (logs written before 2026-11-26 still have `hedge` / `settle`):

| kind | meaning |
|---|---|
| `start`, `window`, `trigger`, `check`, `health`, `error`, `stop` | as in the paper trader |
| `paper_hedge` (`sim: true`) | the paper model's simulated hedge. **Not a trade.** |
| `paper_settle` (`sim: true`) | the paper model's settle. **Not a trade.** It also tells the probe both venues' outcomes. |

The probe adds these:

| kind | content |
|---|---|
| `probe_start` / `probe_stop` | limits, ledger state, CLOB version |
| `meta` | per window: Lighter min/decimals, PM min/tick, condition id |
| `persist` | every trigger at +250 ms: re-priced `edge` after fees, `ok` (≥ 4c), `stale` (reason or null), `stale_guard` (`log` / `skip`), `ages` {trigger, at_250} × {pm, lighter} × {age_ms, lag_ms, since_recv_ms}, both books |
| `skip` | trigger id + reason + sizing (`not_persistent` carries `edge`, `min_edge`; `stale_pm`/`stale_lighter`, only with `STALE_GUARD = "skip"`, carry `at`, `ages`, `limits_ms`) |
| `l_order` | send/ack/fill times (local), client order id, tx hash, status, filled, avg px, exchange timestamps; `purpose: unwind` for unwinds |
| `l_fill` | qty, px, model fee |
| `l_fee` | live, 5–35 s after a Lighter fill (`purpose` entry / unwind): `fee_model_usd`, `fee_charged_usd`, per-trade raw rates, `applied`, `realised_usd` = model − charged (booked) |
| `pm_order` | per hedge attempt: ask, limit, size, status, order id, times |
| `pm_fill` | shares, cost, px, fee |
| `fees` | live, ~5 s later: Polymarket trades' `fee_rate_bps` as charged (logged, not booked) |
| `pair` | hedged qty, both prices, fees, attempts, `pnl_usd` (= `realised_usd`), over-hedge |
| `unwind` / `unhedged` | unwind fill and loss; residual held |
| `balance` | every 60 s: free balances, collateral, Lighter positions, open costs, realised today, flags, skip counts |
| `probe_settle`, `lighter_settled`, `redeem_due`, `settle_unknown` | settlement records (see above) |
| `reconcile`, `reconcile_fail`, `halt`, `loss_cap` | start-up check and stop conditions; `halt.reason` includes `lighter_local_reject`, `pm_local_reject`, `lighter_sign_reject` (with `error`) |
