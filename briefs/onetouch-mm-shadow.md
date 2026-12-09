# One-touch MM shadow (Polymarket "What price will BTC/ETH/SOL/XRP hit")

Paper market maker plus a raw-data recorder. Nothing is sent to the exchange.

## Status (2026-11-26)
- Running on Tokyo as `onetouch-shadow.service` since 2026-11-25 15:15 UTC (code: poly-maker `research/onetouch-rec-1125`, discovery fix: 3,809 events scanned, 255 markets / 510 tokens). Unit edited to `--min-free-gb 15` (from 30), `--keep-days 45`.
- ~3–3.5 GB/day. Disk 77 GB free on 11-25 → floor reached ~12-14 unless `books.sqlite3` (29 GB, stale) is deleted.
- Restarted 2026-11-26 06:54 UTC by `needrestart` after unattended security upgrades (seconds of gap). Memory peak 601 MB against `MemoryMax=600M` (+98 MB swap): raise to 900M if the box has room.

## Assessment rule (frozen 2026-11-26, before any look at P&L from the 11-25 recording)
**Data:** recordings from 2026-11-25 15:15 UTC. Earlier one-day run (11-13) is not used.

**Primary read** (no earlier than 2026-12-16, and only once ≥ 50 levels with at least one fill have resolved):
- `replay.py data/` with the parameters the service runs today (no tuning), `QUEUE=prop`, and again with `LAT=1` and with `QUEUE=trades`.
- Metric: net P&L per $ of maker fills = `spread` + `settle` (open inventory at the read marked as `unreal`, reported separately). Rebates and liquidity rewards excluded (rebates ended at our volume).
- 90% interval: bootstrap by level (market), 2,000 resamples.
- **PASS** only if, under `QUEUE=prop`: net ≥ +1.0¢ per $ with lower bound > 0; ≥ 50 resolved levels; no single level > 25% of the P&L; and net ≥ 0 under `QUEUE=trades` and under `LAT=1`. PASS → a parameter walk-forward (below), then a live minimum-size quote test.
- Otherwise FAIL → stop the service, archive one week of recordings, delete the rest.

**Early kill** (checked once, on 2026-12-02 or later, with ≥ 20 resolved levels): if net per $ under `QUEUE=prop` is ≤ −2¢ with the 90% upper bound < 0, stop the service and skip the 12-16 read.

**Resource kill:** if the free-disk floor is hit before 12-16 and no space can be freed, stop and read whatever has resolved, labelled as short.

**Secondary (only after a PASS):** walk-forward on the recording, dev = 11-25..12-09, holdout = 12-10..12-16, over `LAT`, `PULL_SIG`, `MIN_SPREAD`, `SIZE`; the dev pick must also pass the primary rule on the holdout.

## Deploy (EC2)
```
git clone -b research/onetouch-mm-shadow https://github.com/rawbencis/poly-maker ~/onetouch-mm
cd ~/onetouch-mm/research/onetouch_mm
python3 -m venv .venv && .venv/bin/pip install requests websockets
python3 -m unittest -v test_engine     # 4 offline tests of the fill model
.venv/bin/python shadow.py            # foreground sanity check: expect "subscribed N markets / M tokens", then a JSON line every 60s
sudo cp onetouch-shadow.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now onetouch-shadow
journalctl -u onetouch-shadow -f
```
US-region box: Binance.com blocks US IPs. Add `Environment=BN_WS=wss://data-stream.binance.vision/stream` to the unit file.

## Re-run on recorded data with other params
```
.venv/bin/python replay.py data/                       # same result as the live sim
.venv/bin/python replay.py data/ LAT=1 PULL_SIG=3 SIZE=100 QUEUE=trades
```
`data/rec_YYYYMMDD_HH.jsonl.gz` holds the raw PM WS messages, Binance mids (throttled to 1s or 0.5bp moves), market metadata and resolutions. The recording is the asset: after a few weeks you can walk-forward the params on it.

## Strategy (per token, YES and NO quoted independently)
- Bid: join the best bid, or improve it by 1 tick when the spread is >= 3 ticks. Only quoted when the spread is >= MIN_SPREAD, the mid is within [PMIN, PMAX] and inventory + SIZE <= MAX_INV.
- Ask, once you hold inventory: max(best ask, improved by 1 tick, avg cost + MIN_EDGE).
- Risk-off pulls every order on the level when:
  - spot is within PULL_SIG hourly sigmas of the level,
  - the level has been touched,
  - the market is less than STOP_H hours from its end.
- Leftover inventory is held to resolution and goes into the `settle` bucket.

## Fill model (conservative by design)
- New orders go live, and cancels take effect, only after LAT seconds. Stale quotes can be picked off during that window.
- A trade that prints through your price fills min(trade size, your size).
- A trade at your price only fills the part beyond the queue ahead of you. That queue is the level's size when you placed, minus trades, minus a pro-rata share of cancels (`QUEUE=prop`). `QUEUE=trades` ignores cancels.
- A resting order that becomes marketable (an ask appears at or below your bid) fills at your price. This is adverse selection.
- `rebate` is an estimate: rebateRate × the taker fee from the market's feeSchedule. Liquidity rewards are not modelled.

## Output buckets (match the tweet's decomposition)
- `spread`: realised P&L from your own round trips
- `settle`: P&L of inventory held to resolution
- `unreal`: open inventory marked to mid (YES=1 / NO=0 once touched)
- In the daily table, `picked` counts the adverse cross-fills

## Prior evidence
- 2026-11-13 one-day run: one settlement; ~90% of fills were picked off; settle P&L undetermined.
- Everywhere else in this project, resting fills on Polymarket crypto books are adversely selected (−1.1 to −3¢ in the first second on up/down). Expect FAIL unless the slower one-touch books behave differently.
