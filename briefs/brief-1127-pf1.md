# Brief 2026-11-27: Polymarket-first from Dublin, offline test of the Lighter × Polymarket arb (PF1)

Two parts. **Part A** runs on Tokyo (export Lighter books). **Part B** runs on Dublin (the test). Paper research only.

## Why
Live probe from Tokyo, 11-26/27 (`claude/lighter-pm-arb-candidate.md`): Lighter leg fills 83–87% at 0.0¢ slippage, but the Polymarket hedge lands ~0.8–1 s after the trigger and pays 7.5–9¢ more than the Polymarket price at the trigger; pairs −0.9 to −2.7¢/share (paper +1.8 to +2.6¢ on the same triggers). Hypothesis: the edge is in the Polymarket price at the trigger; taking the Polymarket leg first from Dublin (a few ms from London, fresh book) and the stable Lighter leg second could keep it.

## Hard rules (both boxes)
- No orders, no signing, no keys. Never read `.env`, SSM, wallet files, `~/.bash_history`. No `sudo`, no `systemctl`.
- Don't touch running services: Tokyo `lp-arb-paper`, `lp-arb-shadow`, `lp-arb-probe`, `onetouch-shadow`, recorders, Octopus, poly-maker, superscalper, polyparrot, agent-zero; Dublin `updown-rec`, `updown-act`, `feeds-rec`, `hourly-rec`, `sports`.
- Tokyo: start with `claude --settings ~/overnight-settings.json --permission-mode auto` inside `tmux -L research new -s pf1`. Don't touch `~/lp-arb/code` (pinned) or `~/lp-arb/probe-code`.
- Dublin: `nice -n 15`, one day at a time, RSS < 1.5 GB; if `free -m` shows < 800 MB available, wait or stop and say so.
- Git: new branch `research/pf1` (Dublin, in `~/dublin-retest`) and `research/pf1-export` (Tokyo, in a fresh clone or worktree — not `~/prediction-market-backtesting`, whose origin is upstream). Push branches only; never `main`, never `--force`; grep staged diffs for key-like strings.
- Do not open any holdout day (11-28 onward) in Part B until `frozen/PF1_pick.json` is committed and pushed.

## Part A — Tokyo: export Lighter BTC 15m books
1. Find where Lighter books are recorded (`~/lighter-data`, `~/shadow-rec`, the lp-arb recorder; archived days in `~/archive/shadow-rec/*.tar.zst`). Report which days 2026-11-14..11-27 exist.
2. For each available day write `~/export/lighter-btc15m/YYYY-MM-DD.csv.gz`, one row per book change for BTC 15m binary markets: `t_exch_ms, t_recv_ms, symbol, window_start, bid1, bidsz1, ask1, asksz1, bid2, bidsz2, ask2, asksz2, bid3, bidsz3, ask3, asksz3`. Also export the live probe's `l_fill` timings (`t_send, t_ack, t_fill, exch.transaction_time`) from `~/lp-arb/probe/*.jsonl` and the probe's pair/unwind records to `~/export/probe-1126-1127.jsonl.gz` (no keys are in those files; check anyway).
3. Report sizes and a clock check: median `t_recv − t_exch` per day (expect ~2–4 ms).
4. Commit the export script (not the data) to `research/pf1-export`, push. Print the operator transfer command:
   `scp -3 tokyo:'~/export/lighter-btc15m/*' tokyo:~/export/probe-1126-1127.jsonl.gz dublin:~/lighter-import/` (run from the operator's laptop).
5. The operator reruns step 2 for 11-28..12-04 on 12-05.

## Part B — Dublin: the test
**Data.** Polymarket BTC 15m books and trades from Dublin's recorders (exchange and receive timestamps), Lighter books from `~/lighter-import/`. Join by exchange time. Report clock offsets (Dublin `t_recv − t_exch` for Polymarket; expect ~5–15 ms). Fees: Polymarket 0.05·p(1−p) for BTC 15m from 2026-11-21 00:03 UTC, 0.07 before (census file `reports/dublin/fees_by_window.csv`); Lighter 0.01·p(1−p).

**Splits.** Dev = 2026-11-14..11-23 (Dublin has no 11-24; Lighter-first was frozen on these days, so they're dev only). Validation = 11-25..11-27 (live probe days, used to inspire this; never for selection). **Holdout = 11-28..12-04**, read once on/after 12-05.

**Validation first (V0–V2), before any dev result is read.**
- **V0 Tokyo replay:** simulate the probe as it ran (Lighter first; Tokyo views = exchange time + 2 ms Lighter / + 112 ms Polymarket; +250 ms persistence; Lighter IOC at +500 ms with 300 ms taker hold; Polymarket FAK sent at the Lighter fill + measured probe latency, matched at send + 265 ms, limit ask + 3¢, up to 4 retries ~420 ms apart, then unwind). On 11-26/27, for the probe's own trigger ids, the simulated ¢/share per pair must land within 1.5¢ of the live −2.56 / −1.35¢ on paired triggers, and the Polymarket slippage vs trigger within 2¢ of the live 9.0 / 7.5¢. If it can't, stop and report why — the simulator isn't fit to judge PF1.
- **V1 synthetic:** a planted Polymarket lag that corrects in 300 ms → Polymarket-first from Dublin profits, from Tokyo it doesn't.
- **V2:** Lighter-first at the frozen 500 + 500 ms on dev reproduces the registered holdout's sign (positive) — sanity only.

**PF1 execution model (Dublin).**
- Views at Dublin: Polymarket = exchange time + measured Dublin lag; Lighter = exchange time + 2 ms + 100 ms (Tokyo→Dublin one way; also run +120 ms).
- Trigger: frozen rule's pair cost after both fees ≥ threshold below $1.
- Polymarket leg first: FAK at the seen ask + L¢, sent at trigger + 2 ms, matched at send + 5 ms + Polymarket taker hold (`live` scenario value; also run 250 ms). Fills only up to displayed size at ≤ limit at match time (strict).
- Lighter leg: IOC at the trigger's Lighter price + M¢, sent either (a) after the Polymarket fill is known at Dublin (match + 10 ms) or (b) at the same time as the Polymarket order; arrives +100 ms, matched after Lighter's 300 ms standard taker hold; fills if the quote is still at ≤ limit with size at match time.
- If Polymarket fills and Lighter doesn't: unwind the Polymarket shares with a taker sell at the bid at Lighter-no-fill + 50 ms, fee charged; also report "hold to settlement" instead. If (b) and Lighter fills but Polymarket doesn't: unwind Lighter at its bid after its hold.
- 5 s pause after an attempt; clip 5 shares (also report capped displayed size ≤ 200).

**Dev grid (fixed before the dev run; record it in `frozen/PF1_plan.json`, commit, push):** threshold ∈ {4, 5, 6}¢ × L ∈ {0, 1, 2}¢ × Lighter timing ∈ {(a), (b)} × M ∈ {0, 1}¢ × Lighter view lag ∈ {100, 120} ms = 72 cells. Report every cell: attempts/day, Polymarket fill rate, Lighter fill rate, pairs, unwinds and their cost, ¢/share per attempted share net of everything, $/day at 5 shares, 90% CI by window bootstrap, days positive, share of $ from the last 2 minutes.

**Dev pick:** highest 90% lower bound with ≥ 20 attempts/day at 120 ms Lighter lag (the pessimistic lag). Write `frozen/PF1_pick.json` (cell, code commit), push, then — and only then — run the validation days (11-25..27) descriptively.

**Holdout pass (registered):** on 11-28..12-04, the frozen pick has net ≥ +2.0¢ per attempted share including unwinds, 90% lower bound > 0, ≥ 100 attempts, ≥ 5 of 7 days positive. If the holdout days aren't all recorded yet when dev ends, stop after freezing and print the command to run it.

**Stop early** if no dev cell has a positive point estimate under (a) or (b): write it up as closed.

## Output
`reports/dublin/2026-11-27-pf1.md` on `research/pf1`: verdict first, clock checks, V0–V2, the full dev table, the frozen pick, validation days (descriptive), holdout or its command, deviations. Commit code, frozen files, report; push.
