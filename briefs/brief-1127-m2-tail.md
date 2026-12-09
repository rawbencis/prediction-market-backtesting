# Brief 2026-11-27: OhioAI's late tail buys and the tail side of the final minute (M2, Dublin box)

You are Claude Code on the Dublin recorder box (eu-west-1). Paper research only. Read this whole brief and `docs/box-dublin.md` (branch `research/dublin-1125`) before doing anything. Expected effort: 2–4 hours. Write the report as you go.

## Why
An external dossier on wallet OhioAI (`0x129246beaac356e104c397f0985c11b7469be5a6`), reviewed in `claude/ohioai-dossier-review.md`, claims a second module: with 240–288 s elapsed in a BTC 5m window it spends a fixed ~$10 (was ~$20 in October) on asks of 1–27¢ that a TWAP-aware fair value says are far too cheap. The dossier's evidence is 214 fills and three jackpots.

What we already know (do not retest):
- Settlement and strike are the Chainlink 60 s TWAP (`twap60`), pinned 11-15 and rechecked 11-24.
- 11-24 D2-b: with the USDT basis removed the book is calibrated; **longshots are ~3.5¢ rich at the mid**; z ≤ −2 cells net −1.86 / −0.72¢.
- 11-24 D2-2 (final minute, favourite side, ask 0.90–0.99): no cell at 2 SE in both halves; **where the book was more confident than the model, the book was right** (win 0.97 / 0.93 at an ask of ~0.92).
- Census 11-14..16: takers under 20¢ lose −23.6¢/$.

So the prior is negative. What has not been measured: (a) whether OhioAI's own late tail buys make money and what distinguishes them; (b) the underdog side of the final minute, selected on a large FV − ask gap.

## Hard rules
- No orders, no signing, no keys. Never read `.env`, SSM, wallet files, `~/.bash_history`. No `sudo`, no `systemctl`.
- Don't touch running services or sessions: `updown-rec`, `updown-act`, `feeds-rec`, `hourly-rec`, the `sports` tmux session, evaluators and timers. Don't switch the branch of `~/dublin-retest/repo`.
- **PF1 has priority on this box.** If a PF1 job is running (`pgrep -af pf1`, `tmux ls`), do only M2-0b (network fetch, light) and wait for the rest.
- Memory: every job that reads recordings runs as `systemd-run --user --scope -q -p MemoryMax=800M -p CPUQuota=80% nice -n 19 …`, one day at a time, one job at a time. Nothing heavy 00:12–01:10 UTC. If `free -m` shows < 800 MB available, wait or stop and say so.
- **Do not read:** `~/rd3-res`, `~/mom-res`, `~/breakout-res`, anything `rd45`; rows of wallet `0xc387c2a4` dated 11-24 or later; any up/down data dated 2026-11-28 or later.
- No Binance-triggered rule and no P&L conditioned on a Binance move (R-D3 embargo). Chainlink and `twap60` levels are allowed.
- Git: `git -C ~/overnight-wt worktree add ~/m2-tail -b research/m2-tail research/dublin-1125`. Push that branch only; never `main`, never `--force`. Before every commit: `git diff --cached | grep -iE 'key|secret|private|0x[0-9a-f]{64}'` and stop on a match.
- Session: `tmux new -s m2`, then `claude --settings ~/overnight-settings.json --permission-mode auto`. Don't rely on background timers.
- Network: public Polymarket Data API and Gamma only, ≤ 2 requests/s.

## M2-0. The wallet's own late fills (descriptive; do this first)

**0a. Recorded days** (census `act`, books `pm` / `pmbook`, `feeds-rec` `chainlink` + `twap60`; every recorded day 11-14..11-27, say which days exist). OhioAI's BTC 5m fills with ≥ 240 s elapsed. Per fill: seconds left, price, shares, cost with fee, taker or maker, outcome, and where both feeds exist:
- FV = the TWAP-aware value from `d2_samples.py --final` (Chainlink stream as S, `twap60` at the start second as K);
- strike gap = `twap60` K minus Chainlink spot at the start second, in bp, signed toward the side bought;
- how long the level it bought had been at or below its price before the match, and whether size remained there 500 ms and 2 s after;
- other takers on the same token within ± 1 s (count and shares).

Tables:
1. Staked, paid out, ROI, 90% interval by window bootstrap: all late fills; price ≤ 10¢, 10–30¢, > 30¢; seconds left 60–40, 40–20, 20–5. Each with and without its 3 largest wins.
2. Calibration on its tail fills (price ≤ 30¢): mean price, mean FV, win rate, by FV − price bucket (< 0, 0–5, 5–15, > 15¢). Which is closer to the win rate, the price or the FV?
3. ROI by strike-gap tercile and by side (Up / Down).
4. Race: share of tail fills whose level had stood ≥ 500 ms and ≥ 2 s before the match; share with another taker within 1 s.

**0b. Lifetime** (public Data API v2; `wallet_dissect.py` on branch `research/wallet-dissect`: `fetch`, `settle`). All BTC 5m fills from 2026-08-14 with ≥ 240 s elapsed (block time − 3 s as the match time; say so). Staked, paid out, ROI by month and by the price bands above, with and without the 3 largest wins, interval by window bootstrap. No FV here.

**Stop rule (fixed now).** Close M2 and skip M2-1 if both hold: lifetime tail fills (≤ 30¢) excluding the 3 largest wins have an ROI interval that includes 0 or is below it; and in table 2 the price is at least as close to the win rate as the FV in every bucket.

## M2-1. Tail side of the final minute (dev only; mirror of D2-2)

Write `frozen/M2_plan.json` (everything below), commit and push before any run.

- Markets: BTC 5m, BTC 15m (fee 0.05), ETH 5m (fee 0.01). Days 11-14..11-23. **All ten days are dev:** D2-2 already read both halves on the favourite side.
- Samples: `d2_samples.py --final`, 1 s from 60 to 5 s left, only where Chainlink and `twap60` both exist. Side eligible when its ask ≤ 0.30 with ≥ 5 shares.
- Cells: gap g = FV − ask − fee ∈ {5–10, 10–20, ≥ 20}¢ × seconds left {60–40, 40–20, 20–5} × ask {≤ 5, 5–15, 15–30}¢ = 27 per market. Also the same grid split by strike-gap sign (toward / against the side).
- Trade: one FAK per window per side per cell at the first second in the cell, matched at t + 205 ms against the standing top of book; pessimistic fill = size still there at t + 305 ms.
- Per cell: windows, fill rate, mean ask, mean FV, win rate, edge_net ¢/share and ROI per $, SE by window floored at the binomial SE, both five-day halves, and the smallest edge detectable at 2.5 SE.
- **Freeze** at most 2 cells: ≥ 30 filled windows, edge_net > 0 at t ≥ 2.5 on the ten days, positive in both halves, positive under the pessimistic fill. Write `frozen/M2_pick.json` and push. If none qualifies: **closed**, no holdout.
- **Holdout (registered, do not run now):** the first 14 fully recorded days from 2026-11-29, read once on or after 12-13. Pass: edge_net ≥ +3¢/share with t ≥ 2, pessimistic fill > 0, ≥ 40 fills. Print the command.

## Output
`reports/dublin/2026-11-27-m2-tail.md` on `research/m2-tail`: verdict first (closed / frozen pick waiting on holdout), days and feed coverage used, M2-0 tables, the stop-rule outcome, the M2-1 grid, the frozen pick or the closing statement, deviations from this brief. Commit code, frozen files and report; push the branch.
