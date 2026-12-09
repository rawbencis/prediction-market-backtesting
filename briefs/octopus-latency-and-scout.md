# Octopus — signal latency rewrite and scout recovery (2026-11-14)

Repo `rawbencis/octopus`, branch `feat/signal-sources` (latest `b8d10b8`). Live on Tokyo from `releases/aac85d0` (dir name stale; holds `b8d10b8`). Rollback release: `releases/16fa340`.

## Architecture review
- Three layers: signal intake, decision (routing/caps/latches), execution + ledger. Only signal intake was slow: Alchemy Polygon logs see a trade after settlement, 2.5–4 s after match.
- Decision and execution untouched (audited, latency-tuned, ~1,100 tests).
- Alchemy consumers: tentacle_ws (2 filtered subscriptions, cheap), `live_indexer.py` cron every 5 min (unfiltered eth_getLogs into a `fills` table nothing in scout/paper/live reads — likely the main Alchemy cost, not yet changed), capacity_shadow (duplicate subscription), mirror block-timestamp lookups.

## New signal layer (`signal_feed.py`)
- Polymarket RTDS `activity/trades` (public, no key) as a second source. `OCTOPUS_SIGNAL_SOURCE`: chain (default) | observe | race | rtds.
- One trade = one signal across sources via the (tx, token, side, owner) latch; no-tx RTDS trades never trade; RTDS trades aged from trade timestamp, dropped if >30 s old; RTDS payload seeds the token cache (no cold Gamma lookup).
- Per-source arrival log `<state>/signal_latency/`; `signal_feed.py probe | report | compare`.
- Intended end state: `race` (chain covers RTDS reconnect gaps; RTDS has no replay).

## Deployment state
- Tokyo live: `OCTOPUS_SIGNAL_SOURCE=observe` via drop-in `signal-source.conf`. Log: `/home/ubuntu/up_down_research/copypants/logs/tentacle_ws.log`.
- Dublin (54.73.242.206): paper shadow `octopus-shadow.service`, `rtds` only, no Alchemy/trading keys, state `~/octopus-shadow`, sweeper timer. Read-only deploy key `dublin-octopus-ro`. Watchlist synced manually from Tokyo (base64 tar).
- RTDS stream delay first look: Tokyo p50/p90/p99 376/470/557 ms, Dublin 355/401/456 ms — location barely matters on the signal side; Dublin's gain is the order leg (~2 ms vs ~240 ms).

## Incident cleared
- Live BUY halt since 2026-11-13 ~15:21 UTC: maker order on `cs2-4m1-all-2026-11-13` with unknown fill. Reconciler cannot prove inactive markets. `halt_evidence.py` (read-only: order record, CLOB trades, Data API activity, on-chain ERC1155 balance with positive control) proved zero fill; cleared pending row 597, idem key, halt.

## Scout
- Since the v2 Data API migration (2026-11-04) the scout published nothing: ~52% of the 200-wallet seed dropped for >1,000 closed positions (v2 CLOSED sorts by REALIZED_PNL desc, so a prefix would be biased; old code dropped the wallet).
- Fix: such wallets are ranked on all CLOSED rows in the most recent complete window (30/14/7 d, sorted by TIMESTAMP). Funnel 84→149 rankable, 48→100 candidates, 4→8 passes.
- Operator decision: shadow mode now drops wallets whose copy replay mean ≤ 0 (`OCTOPUS_SCOUT_MIN_COPY_MEAN_C`). Missing replay keeps legacy verdict.
- Published 2026-11-14 11:34 UTC: 6 wallets (0x9c56 +35.8, 0xf1f9 +13.7, 0x23d8 +4.5, 0x12ec +3.3, 0xe16d +1.4, 0xfa88 +0.1 c/share copy edge). Only the first two have a positive lower bound.
- scout_verify now reports OVERDUE instead of a green OK for a 48h+ watchlist.

## Open
- `signal_feed.py report` on Tokyo after real leader fills → decide `race`.
- Tokyo vs Dublin `compare` after ~1 day.
- Remaining scout cuts: 32 wallets over cap even in 7 d (bots), 18 with one bad data row, 14 incomplete activity.
- live_indexer Alchemy spend.
- scout.log lines doubled (cron `>>` plus pipeline `tee`).
