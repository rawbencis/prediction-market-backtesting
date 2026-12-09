# Brief: Tokyo box, 2026-11-24 → 25 (UTC)

You are Claude Code on the Tokyo research box (ap-northeast-1). Work unattended for up to 8 hours. A sister session runs on the Dublin recorder box at the same time; the only channel between you is GitHub (`rawbencis/prediction-market-backtesting`, public, readable without credentials).

Read first: `reports/tokyo/2026-11-24-tokyo.md` (your own report from today, branch `research/overnight-1124-tokyo`) and the code branch `research/overnight-1124-tokyo-code` (`overnight/t1_arb.py`, `overnight/t1_desc.py`, `overnight/T4_RECORDER_SPEC.md`, `frozen/t1_lighter_pm_arb.json`, `frozen/t1_shadow_candidate.json`). Work in `~/lighter-flips` on a new branch `research/lp-arb` from `research/overnight-1124-tokyo-code`.

**Goal.** Put the one candidate (Lighter × Polymarket arb above 4¢, BTC) into a running paper shadow, restart the one-touch recorder, free disk, and leave notes good enough that a new session can pick any of this up cold.

## Hard rules
1. **No orders, no signing.** Nothing you build tonight may load a private key, API secret or signer. Do not read `.env` files, SSM parameters or wallet files.
2. **Do not touch other people's or live processes:** Octopus (`~/releases`, `tentacle_ws`), `/home/polymaker`, poly-maker-live, agent-zero / `a0`, `backtest.null_baskets`, `updown-rec` (`shadow_rec.py`), the Lighter recorder (`lighter_rec.py`), `poly-smart-flow-resolve`. Read their outputs only.
3. **No sudo, no systemctl.** For anything that must run as a service, write the unit file into the repo and print the exact install commands in the report; the operator installs them.
4. **Heavy jobs:** one at a time, `systemd-run --user --scope -q -p MemoryMax=1500M -p CPUQuota=60% nice -n 19 …`. Two unrelated `null_baskets` jobs may still be using both cores; that is expected.
5. **Long waits:** never rely on a background timer to resume you; sessions on this box have been restarted and the timers died with them. Poll with short sleeps instead, and write the report as you go.
6. **Freeze before reading.** Any new rule goes to `frozen/*.json` and is committed before its data is read.

## T1. Holdout rerun with the fees actually charged (first, ~30 min)
Your registered read took each market's fee from Gamma's current `feeSchedule`, which shows 0.01 for older BTC 15m and ETH markets. Dublin's trade census shows takers actually paid **0.070 on every asset on 11-19**, then **0.05 on BTC 5m/15m and 0.01 on alts from 11-22**.
- The Dublin session will push `reports/dublin/fees_by_window.csv` (columns: `asset,tf,window_start_utc,fee_rate,source,n_taker_rows`) to branch `research/dublin-1125` within its first hour. Poll `git fetch -q https://github.com/rawbencis/prediction-market-backtesting research/dublin-1125` every 10 minutes and use the file once it appears.
- If it has not appeared after 2 hours: use 0.07 for every window starting before 2026-11-20 23:59 UTC and Gamma's rate after, and say so.
- Rerun the frozen T1 rule on 11-13..23 with those fees, all rows of your holdout and robustness tables. This is a correction of the registered read's fee input, not a new test; label it that way. State the result against the four registered criteria.

## T2. Batch shadow evaluator (the shadow of record)
The candidate's shadow is the same frozen rule run on fresh recorded data. Both recorders it needs already run on this box (Lighter ~2 ms, Polymarket ~116 ms late, both with exchange timestamps), and the holdout was measured with exactly this box's receive times. **One box is enough for the paper stage.** Write the reasoning into the notes (T6).
- `lp_arb/shadow_eval.py`: for one completed UTC day, run the frozen T1 rule (reuse `t1_arb.py` / `market_metrics`; no logic changes), BTC primary, ETH descriptive. Fee per window: the census CSV where it covers the window, else Gamma's current rate.
- Per day, write `~/lp-arb/shadow/YYYY-MM-DD.json` and append a row to `~/lp-arb/shadow/days.csv`: fills, ¢/share, $ at 500+500, 1 s + 1 s, pessimistic fill, 5-share clips; Lighter quote persistence at +100/+300/+500 ms; share raced by a real Lighter taker; share of $ in the last 2 minutes; settlement agreement; share of fills near a 712772 print; Polymarket recorder health that day (disconnects, `1013` closes, rows > 1 s late, gaps > 5 s).
- `lp_arb/shadow_report.py`: cumulative table and the pass/kill check exactly as in `frozen/t1_shadow_candidate.json`. **Count starts 2026-11-25 00:00 UTC.** Days before it are not counted.
- Unit files in `deploy/`: `lp-arb-shadow.service` + `.timer` (daily 00:50 UTC, `Persistent=true`, Nice=19, MemoryMax=1500M, runs eval for the previous day then the report). Test by running it by hand on 11-23 and checking it reproduces your holdout numbers for that day.

## T3. Real-time paper trader (paper only)
A live process that sees what the bot would see and logs what it would do, so its decisions can be checked against the batch shadow and so the code is ready if the operator later approves a probe.
- `lp_arb/paper.py`, asyncio, one process: Lighter read-only websocket (`wss://mainnet.zklighter.elliot.ai/stream?readonly=true`, order book and trades for the live BTC 15m up/down market, discovered via `GET /api/v1/events?tag=btc-updown-15m`), and the Polymarket market websocket for the same window's two tokens (discover via Gamma). Roll to the next window automatically.
- On every book update evaluate the frozen trigger. On a trigger, log `{t_local, t_exch both venues, window, side, Lighter px/size, PM ask/size, pair cost after fees}`, then at +300 ms and +500 ms log whether the Lighter quote is still there, and at +1000 ms the PM ask the hedge would get. Paper P&L per pair at settlement. Respect the frozen 5 s pause.
- **Paper mode only.** No signing library imported. Leave clearly marked stubs (`raise NotImplementedError`) where a live Lighter IOC and a Polymarket FAK hedge would go, with the probe caps from the candidate file written as constants beside them.
- Logs: `~/lp-arb/paper/YYYY-MM-DD.jsonl`, rotated daily, capped at 200 MB/day. Reconnect with backoff; never crash the process on one bad message.
- `lp_arb/paper_vs_shadow.py`: per day, triggers in paper vs batch shadow, matched by window and time (±1 s), with reasons for mismatches.
- Unit `deploy/lp-arb-paper.service`: Restart=always, Nice=10, MemoryMax=300M, CPUQuota=25%. Test in the foreground for 30 minutes (BTC 15m windows trade constantly), show the log lines.

## T4. One-touch recorder restart
Your T5b found one day of data (11-12..13) with truncated gzip tails.
- Code: `~/onetouch-mm` (poly-maker, `research/onetouch-mm-shadow`). Commit on a new branch `research/onetouch-rec-1125`.
- Fix: close and finish each hourly `.jsonl.gz` cleanly on rotation and on SIGTERM; make `replay.py` stop a truncated file instead of the run (port your `t5_onetouch.py` handling); add `--keep-days 45` pruning of `data/`; check the Gamma discovery still finds the markets (earlier fix: page until an empty page).
- Measure its size: run it 20 minutes in the foreground, report MB/hour and projected GB/day.
- Unit `deploy/onetouch-shadow.service` (copy the old one): Restart=always, Nice=15, CPUQuota=30%, MemoryMax=600M, `BN_WS` only if Binance blocks this region.
- State in the report: it needs ≥ 3 weeks and ≥ 50 resolved levels before its settle bucket means anything (read no earlier than 2026-12-16).

## T5. Disk cleanup (Tokyo)
Root: 387 G, 86 G free. Build a full table first (`du -xh --max-depth=2 ~ | sort -h | tail -60`, plus `/var/log`, `~/.cache`, `/tmp`), then:
- **Delete without asking** (our own regenerable files only): `~/lighter-flips/overnight/out/**/*.pkl`, `out/t3/samples.npz`, `out/t4/hist/`, `out/t4/binance/`, `out/t4/books.jsonl.gz` once their summaries are in `reports/tokyo/`; `__pycache__`; `~/.cache/pip`; research logs of ours older than 7 days. Record each with its size.
- **Never delete:** recordings (`~/shadow-rec`, `~/lighter-data`, `~/stwf2-cache`, `~/binance_1s`, `~/btc1s`, `~/onetouch-mm/.../data`), any database, anything under `/home/polymaker`, `~/releases`, agent-zero, null_baskets or any directory you did not create, `frozen/`, `reports/`.
- **Everything else over 500 MB** goes into a table for the operator: path, size, what it is, last modified, your recommendation (keep / compress / delete) and the exact command. Specifically assess `~/poly-smart-flow/data/books.sqlite3` (29 G, last written 11-04): offer `zstd -19 --long` to a `.zst` beside it with a checksum check, original left in place for the operator to remove.
- Write `deploy/tokyo-retention.md`: which recordings are needed until when (T1 shadow needs `~/shadow-rec` and `~/lighter-data` from 11-25 for 14 days plus margin), and a proposed retention per directory.

## T6. Notes (do this throughout; finish by the end)
Write `docs/box-tokyo.md` in the repo, for a reader with no context:
- every service and timer on this box that belongs to this research (name, what it does, unit file, logs, how to check it, how to stop it), and the ones that are not ours and must not be touched;
- every data directory: format (field list of each binary row type, with the code that writes it), time base, retention, size per day;
- every evaluator and how to run it, with example commands;
- the latency facts measured here (Lighter feed ~2 ms, Polymarket feed ~116 ms, Tokyo→London order path, Polymarket taker hold ~150 ms, Lighter taker hold 300 ms standard / 140 ms premium);
- why one box suffices for the paper shadow, and for a later live probe: the hedge can only be sent after the Lighter fill, which is known in Tokyo first; Tokyo→London directly (~120 ms + 150 ms hold) costs about the same as relaying the fill to Dublin (~110 ms) and sending from there. Measure the Tokyo→Dublin one-way time with a single `ping` / TCP-connect to the Dublin box's public IP 54.73.242.206 and put the number in;
- the registered and frozen tests that live on this box, with their read dates;
- the git branches that hold this box's work.

## Deliverables
- Report `reports/tokyo/2026-11-25-tokyo.md`: verdict lines; T1 corrected table; T2 shadow test on 11-23 vs holdout; T3 30-minute paper log summary; T4 size measurement; T5 deleted/freed table and operator table; then **one block of exact operator commands** to install and start `lp-arb-shadow.timer`, `lp-arb-paper.service`, `onetouch-shadow.service`, and the cleanup commands it recommends.
- Push `research/lp-arb` (code, units, docs, report) and `research/onetouch-rec-1125` (poly-maker). Research branches only; no `main`, no force, no deletes. Before each commit read `git status --short` and grep the staged diff for key-like strings.
