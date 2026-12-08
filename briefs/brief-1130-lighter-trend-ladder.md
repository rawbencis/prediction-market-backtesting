# Tokyo brief 2026-11-30: trend ladder on Lighter binaries (TL1)

You are Claude Code on the Tokyo research box (ap-northeast-1). Paper research only. Read this whole brief before doing anything. Write the report as you go.

## Hard rules
1. **No orders, no signing, no accounts.** Never read `.env`, SSM parameters, wallet files or `~/.bash_history`. No `sudo`, no `systemctl`.
2. **This box runs live money.** Never start, stop, restart or edit: Octopus (`~/releases`, `tentacle_ws`), `/home/polymaker`, poly-maker, superscalper, polyparrot, agent-zero, `lp-arb-paper`, `lp-arb-shadow.timer`, `onetouch-shadow`, `updown-rec`, the Lighter recorder, the Pascal recorder. Read their outputs only. Don't touch `~/lp-arb/code` or `~/lp-arb/probe-code`.
3. Session: `tmux -L research new -s tl1`, then `claude --settings ~/overnight-settings.json --permission-mode auto`. Never run git or python from `~`.
4. One heavy job at a time: `systemd-run --user --scope -q -p MemoryMax=1500M -p CPUQuota=60% nice -n 19 …`. Check `free -m`, `uptime` and `df -h ~` first. Process one day at a time; never load a whole day into memory.
5. **Closed data.** Do not analyse Lighter or Polymarket up/down data from 2026-11-28 on (PF1's holdout) until this brief says so. Do not read `~/rd3-res`, `~/mom-res`, `~/breakout-res`, anything named `rd45`. In `reports/tokyo/2026-11-27-pascal-lighter.md` (if it exists) read P0 and L1-D only; skip L1's holdout section until the TL1 pick is frozen.
6. Network: Lighter public API and read-only socket, Binance public data. At most 1 REST request/s.
7. **Freeze before holdout.** Plans and picks go to `frozen/`, committed and pushed before the data they govern is opened. Holdouts are read once.
8. Git: new worktree `~/trend-ladder`, new branch `research/lighter-trend-ladder` from `research/lp-arb` (or the branch `docs/box-tokyo.md` names for the Lighter loaders). Push that branch only; never `main`, never `--force`. Before every commit: `git diff --cached | grep -iE 'key|secret|private|0x[0-9a-f]{64}'` and stop on a match.
9. Never rely on a background timer to resume you.

## The idea (operator's)
The dip ladder with take-profit failed on up/down (LT1: 11,232 cells, all negative) because the token settles at 0 or 1 and dips don't come back. The opposite: **buy strength.** A model sets a direction for the window; buy that side on Lighter's BTC/ETH 15m or 1h binaries as its price rises, rung by rung; hold to settlement.

## What past evidence says (design constraints)
- **On a binary each higher rung costs more and can win less.** At 75¢ the rung risks 75 to make 25. The payoff is a high hit rate with a rare large loss, like the take-profit ladder. Net per share = win rate − price paid − fee. The ladder and the bias only select which favourites are bought. **The whole question is whether Lighter's favourites are underpriced at the ask.**
- Polymarket 5m/15m is calibrated within 1–2 points; buying the run once it confirms was 0 at the trigger and negative 500 ms later. Lighter's price leads Polymarket's by ~130 ms. Lighter calibration has never been measured directly.
- The one positive hint: on Polymarket's old 1h series (point-in-time settlement, ended 11-18) favourites read 1–3¢ cheap against a ~0.7¢ hurdle. Lighter's 1h settles the same way (end ≥ start).
- Side models picked the winner 46–52% of the time in LT1. Every bias is tested against its mirror and a random side.
- Lighter 15m book: median spread 4¢, ≤ 2¢ for 17–23% of the time; tight quotes ~30 shares, the wide maker 700–800. Taker fee 0.01·p(1−p), maker 0. Live probe: Lighter IOCs filled 83–87% at 0¢ slippage.
- Resting bids on Lighter are adversely selected (−3 to −12¢). The maker entry below is descriptive only.

## Part A. 15m, existing recordings

**Data.** `~/lighter-data` (BTC/ETH 15m: top 3 levels, trades with account ids, outcomes, Chainlink 1 s). Binance 1m/1s for the bias models. One book per market quoted as the Up price: Up ask = ask; Down ask = 1 − bid. View lag at this box: Lighter + 2 ms.
**Dev 2026-11-11..11-20. Holdout A 11-21..11-27.** Forward holdout B 11-28..12-11 (see pass rule).

**Frozen design: write `frozen/TL1_plan.json`, commit and push before any dev run.**

Records, simulated once for both sides of every window:
- **Level** L ∈ {55, 60, 65, 70, 75, 80}¢. Trigger: the first time the side's mid ≥ L in that window. One trigger per (window, side, level).
- **Taker entry (primary).** IOC buy sent at the trigger, limit = the ask seen (also report + 1¢). It matches D ms after arrival, D ∈ {300 (standard, primary), 160}; look up the live probe's measured send → match time and say which D it supports. Fill only if the ask at match time ≤ limit, capped at displayed size. 5 shares (report 30 beside it). Pessimistic row: the quote must still show ≥ 5 shares 100 ms after the match.
- Stored per record: asset, window, side, level, trigger time, minutes left, ask, spread, filled, fill price, fee, outcome, P&L to settlement, side's mid 5 s / 30 s / 120 s later.
- **Exits.** E1 hold to settlement (primary). E2 stop: if the side's bid falls to fill − 15¢, sell at the bid as taker (same D, fee). E2 is reported beside E1; by the martingale argument it should not add value.

Filters over the records (no extra simulation):
- **Spread gate** at the trigger: ≤ 2¢, ≤ 4¢, any.
- **Time left** at the trigger: [15, 10), [10, 5), [5, 2) min. Triggers with < 2 min left are reported separately and never picked.
- **Bias** (computed only from data before window open; each also on its mirror): `ANY` (whichever side triggers), `R` (seeded random), `S1` (previous window's outcome), `M15`, `M60`, `M240` (sign of the asset's return over 15 / 60 / 240 min), `EMA` (last 1m close − EMA 20), `D24` (close above or below the midpoint of the trailing 24 h range).
- **Ladders:** single levels, and the stacks {55..75}, {60, 70}, {70, 75, 80}.

**Maker entry (descriptive, never picked).** At the trigger post a bid at best bid + 1¢ when the spread is ≥ 2¢; rest 10 s; fills only from recorded taker sells at our price or through it, up to their size. Report fill rate, markout vs Lighter mid at 5 s / 30 s, and ¢/share to settlement.

**Validation before reading any dev result**
- V1: synthetic calibrated binary (true probability = mid, 2¢ spread) → every level nets −(half-spread + fee) within 0.2¢; bias minus mirror ≈ 0.
- V2: planted underpricing (favourites win 3 points more than the mid) → levels net ≈ +3¢ minus costs.
- V3: recorded outcomes agree with Chainlink end ≥ start on ≥ 99.5% of windows; buying both sides at the asks never costs less than $1 after fees in the records (if it does, the book reconstruction is wrong).
- V4: simulated IOC fill rate at D = 300 beside the live probe's 83–87% (context; different triggers).

**Dev read**
- **Calibration table first:** level × time left × spread gate, per asset and pooled: triggers, fill rate, mean price paid, fee, win rate, net ¢/share with 90% CI. Bootstrap by window, keeping BTC and ETH of the same window together.
- Bias table: each model minus its mirror, per level and for each ladder.
- Ladder table: fills/day, net ¢/share, $/day at 5 and 30 shares, hit rate, mean loss on losing rungs, worst window, worst day.
- Count every cell looked at and how many would clear +1¢ by chance. State the smallest edge the dev sample can detect (about 2.5 SE).
- **Stop early:** if no cell with ≥ 150 dev fills has net ≥ +1.0¢/share under taker entry, D = 300, E1: write it up as closed and do not open holdout A.
- **Dev pick:** highest dev 90% lower bound among cells with ≥ 150 dev fills. Write `frozen/TL1_pick.json` (level or ladder, time bucket, spread gate, bias, asset scope, D, code commit) and push before opening 11-21.

**Holdout (registered)**
- **PASS:** on holdout A the frozen pick nets ≥ +1.0¢/share with 90% lower bound > 0, ≥ 150 fills, positive on ≥ 5 of 7 days.
- **EXTEND:** net ≥ +1.0¢/share but lower bound ≤ 0. Then holdout B (11-28..12-11) is read once, after PF1's holdout has been read and 12-11 is recorded: pass needs B alone ≥ +1.0¢/share and A + B pooled with lower bound > 0. Write the exact command and stop.
- **FAIL:** anything else.
- Report the whole grid's holdout distribution as context, not as a selection.

## Part B. 1h (data first)
1. **Facts (docs and public endpoints):** is the Lighter 1h up/down series live for BTC and ETH; its discovery tag; settlement rule quoted; when trading opens. Is it already recorded on this box?
2. **Book snapshot:** 30 minutes on the read-only socket for the live 1h markets: spread, size at best, trades per minute, beside 15m over the same minutes.
3. **History:** does the public API return trades for settled binary markets, and how far back (launch was 2026-10-19)? If it does, pull every BTC/ETH 1h and 15m trade up to 2026-11-27 with outcomes and report, descriptively: taker buys of the favourite side by price band (55–60 … 80–90) × time left: count, mean price, win rate, fee, net ¢/share, clustered by window; with and without the top 3 taker accounts. This selects nothing.
4. **Recorder:** if 1h is not recorded, run a copy of `lighter_rec.py` for the 1h markets in a `tmux -L research` window (do not edit or restart the running recorder): read-only, RSS < 200 MB, ≤ 200 MB/day, exits at < 20 GB free. Write `deploy/lighter-1h-rec.service` and print the install commands for the operator.
5. **Forward rule:** write `frozen/TL1H_plan.json` now: the Part A design with time-left buckets [60, 40), [40, 20), [20, 5) min and biases `ANY`, `R`, `S1`, `M60`, `M240`, `D24`; dev = the first 21 full recorded days, holdout = the next 21; same stop, pick and pass rules with ≥ 150 fills. Print the dev and holdout commands with their dates.

## Output
`reports/tokyo/2026-11-30-lighter-trend-ladder.md` on `research/lighter-trend-ladder`: verdict first (one line each for 15m and 1h, with the number that decides it), validation, the calibration table, bias-vs-mirror, top 10 dev cells, the frozen pick, holdout A or the reason it was skipped, Part B facts, history table and recorder status with install commands, disk days left, deviations from this brief. Commit code, frozen files and report; push the branch.
