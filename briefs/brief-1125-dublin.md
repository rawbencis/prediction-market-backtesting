# Brief: Dublin recorder box, 2026-11-24 → 25 (UTC)

You are Claude Code on the Dublin recorder box (eu-west-1). Work unattended for up to 8 hours. A sister session runs on the Tokyo box at the same time; the only channel between you is GitHub (`rawbencis/prediction-market-backtesting`). Your own report from last night is `~/reports/2026-11-24-dublin.md` (pushed on `research/overnight-1124-dublin`); read its D0 and §6 first.

Work in `~/overnight-wt` on a new branch `research/dublin-1125` from `research/overnight-1124-dublin`.

**Goal.** Give Tokyo the real fee history, stop the disk from filling, start the 1h/4h recorder, and leave notes good enough that a new session can pick any of this up cold.

## Hard rules
1. **No orders, no signing.** Do not read credentials or `.env` files.
2. **Do not stop, restart, edit or reinstall running services** (`updown-rec`, `updown-act`, `feeds-rec`, `octopus-shadow`, evals, timers). Changes to them are written as patches and unit files in the repo, with exact commands for the operator.
3. **Heavy jobs:** one at a time, `systemd-run --user --scope -q -p MemoryMax=800M -p CPUQuota=80% nice -n 19 …`. Nothing heavy between 00:12 and 01:10 UTC.
4. **Do not read registered results** (`~/rd3-res`, `~/mom-res`, `~/breakout-res`, `rd45`), and do not read 11-24+ data for wallet `0xc387c2a4` (its watch is frozen until 12-07).
5. **Long waits:** don't rely on background timers to resume you; poll with short sleeps and write the report as you go.

## D1. Fee history for Tokyo (first, push within the hour)
From the census taker rows (fee ÷ (size·p·(1−p))), per asset × timeframe × window, 2026-11-11 → latest settled window:
- `reports/dublin/fees_by_window.csv` with columns `asset,tf,window_start_utc,fee_rate,source,n_taker_rows`; `fee_rate` = median per window; `source` = `census` (or `none` if no taker rows).
- The exact first window charged at the new rate, per asset and timeframe, and whether the switch was by window creation time or by clock time.
- Commit and **push `research/dublin-1125` immediately**; Tokyo is polling for it. Use the SSH remote that worked last night.

## D2. Disk: stop it filling before ~12-02
Last night: 58 G disk, 25 G free, ~2.8 G/day; `updown-rec` keeps 60 days, `feeds-rec` never prunes; days 11-14..22 hard-linked into `~/keep/`.
1. **Measure:** size per day per stream for `~/shadow-rec` (`pm`, `tr`, `bn`, `act`) and `~/feeds-rec` (Chainlink, TWAP60, Coinbase, Deribit, 5-level `pmbook`, anything else).
2. **Retention need** (write it as a table): which days each pending item reads.
   - R-D1/R-D2/R-D3 shadow day-14 read on 11-29 (from 11-15); R-D4/R-D5 ~12-02 (from 11-18); fav-hedge B (11-21..27); `0xc387c2a4` watch (11-24..12-07, census + `pmbook`); the Tokyo T1 shadow does **not** need this box.
   - Coinbase and Deribit research is closed (your D4); they are needed only until those days are archived.
3. **Delete now without asking** (our own regenerable files): `~/overnight-wt/out/` intermediates whose results are in pushed reports (pickles, npz, per-fill dumps; keep text tables), `__pycache__`, `~/.cache/pip`, our logs older than 7 days. Record each with its size.
4. **`~/keep/`:** it blocks future space. For every file, check the original still exists with link count ≥ 2 (`find ~/keep -type f -links 1` must print nothing), then remove `~/keep/` and say how many files and bytes it held.
5. **Archive check:** test whether this box can write to S3 (`aws sts get-caller-identity`, then `aws s3 ls`). Report what you find; do not create buckets. If a bucket is writable, write `deploy/archive-to-s3.sh` (zstd per hour file, upload, verify size and checksum, delete only verified local copies older than N days) for the operator to run; else write the same script targeting a local `.zst` archive.
6. **Patches for the operator** (do not deploy):
   - `feeds_rec.py`: a `--keep-days` option (default 30), and flags to switch off Coinbase and Deribit streams.
   - A new `feeds-rec` unit drop-in using them.
   - Projected free space per day after each step, and the date the disk would fill with and without the operator steps.

## D3. 1h / 4h recorder (open question from the Tokyo T4)
Spec: `overnight/T4_RECORDER_SPEC.md` on branch `research/overnight-1124-tokyo-code` (fetch it). Settlement of the new series is "Chainlink TWAP over the window ≥ price at the start". Summary:
- Markets `btc-updown-1h-<epoch>`, `eth-updown-1h-<epoch>`, `btc-updown-4h-<epoch>`, `eth-updown-4h-<epoch>`; discover each new window from Gamma at T−10 min (Gamma `/events` needs `Accept-Encoding: gzip` for `limit` > 50), subscribe to both tokens, drop at close + 5 min.
- Write the same binary rows as `shadow_rec.py` (`pm` top of book in exchange time; `tr` prints with side, size, tx hash), plus a top-5 depth row every 1 s per token, and a REST `/book` re-snapshot every 60 s.
- Reference: `feeds-rec` already records the legacy Chainlink and TWAP60 topics; don't duplicate them. Add only what is missing: the official start and end values from Gamma after resolution, and the resolution text.
- New file `hourly_rec.py` in `~/dublin-retest/repo` (where `feeds_rec.py` lives) on a new branch `research/hourly-rec`, writing to `~/hourly-rec/YYYY-MM-DD/`, `--keep-days 60`.
- Test in the foreground for 70 minutes so it covers one full 1h window and a 4h roll if one falls in it: rows per stream, MB/hour, projected GB/day (expected < 50 MB/day), reconnects.
- Unit `deploy/hourly-rec.service`: Restart=always, Nice=10, MemoryMax=300M, CPUQuota=20%.
- Write `frozen/H1_plan.json` now, before any data exists: dev = the first 21 days from the start date, holdout = the next 14; the fair-value model to fit on dev (TWAP-aware: expected window average vs start, given the elapsed part); bar edge_net ≥ +1¢/share after half-spread and the 0.01·p(1−p) fee with the 90% interval above 0. Note that PolyBolt (authenticated Chainlink TWAP feed, gap-free) is preferable to the legacy topic and needs operator-supplied API-only credentials.

## D4. Unfinished from last night
- Push `~/poly-maker` branch `research/overnight-shadow-arena` (17 local commits), after the usual checks.
- Add the 11-29 and ~12-02 registered reads as a checklist in the notes (D5) with the exact commands, so whoever runs them doesn't have to reconstruct them. Do not run them.

## D5. Notes (do this throughout; finish by the end)
Write `docs/box-dublin.md` in the repo, for a reader with no context:
- every service and timer on this box (name, purpose, unit, logs, health check, how to stop it), including `hourly-rec` once installed;
- every data directory: format (field list of each binary row type and the code that writes it), time base, retention, size per day;
- the `live` and `dublin` simulation scenarios and where they are implemented (`dsim`, `dsim_strict`, the 15m and MM harnesses), with what each was calibrated against;
- every evaluator and research script still useful, with example commands (`act_rec.py`, `fair_map.py`, `lvl_report.py`, `mk_level.py`, the D1–D5 scripts, the MM replay);
- the registered and frozen tests with their files, counting windows and read dates;
- measured latencies (order post/cancel acks, taker hold ~150 ms, book move → order on book ~190 ms, feed delays per venue);
- the git branches that hold this box's work, and which remote each checkout pushes to.
Also write `docs/research-index.md`: a one-page map from each research family to its report section, code and branch, using last night's summary table as the start.

## Deliverables
- Report `reports/dublin/2026-11-25-dublin.md`: D1 summary; D2 tables (sizes, retention need, deleted, operator steps, fill-date projection); D3 test results; D4 status; then **one block of exact operator commands** (install `hourly-rec`, deploy the `feeds-rec` drop-in, run the archive script) in the order to run them.
- Push `research/dublin-1125`, `research/hourly-rec`, `research/overnight-shadow-arena`. Research branches only; no `main`, no force, no deletes. Before each commit read `git status --short` and grep the staged diff for key-like strings.
