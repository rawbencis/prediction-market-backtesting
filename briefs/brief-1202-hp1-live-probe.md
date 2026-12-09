# Tokyo brief 2026-12-02: live probe for the hour-end pair on Lighter (HP1 probe)

You are a build session on the Tokyo box. You write and test code. **You never trade, never read credentials, and never start the live process.** The operator does that. Read the whole brief first.

## Hard rules
- Session: `tmux -L research new -s hp1probe`, then `claude --settings ~/overnight-settings.json --permission-mode auto`. Never run git or python from `~`.
- Never run `aws ssm`, never read `.env`, wallet files, `~/.bash_history` or any `/lparb/probe` value. Never print, log or commit a key or a signed payload. Tests use fakes; dry mode must never call SSM (assert it in a test).
- No `sudo`, no `systemctl`. Write the unit file and print the operator commands.
- Don't touch running processes or their worktrees: Octopus, `/home/polymaker`, poly-maker, superscalper, polyparrot, agent-zero, `lp-arb-paper`, `lp-arb-shadow.timer`, `onetouch-shadow`, the 15m and 1h Lighter recorders (`tl1:rec1h`, `~/trend-ladder`), the Pascal recorder, `~/lp-arb/code`, `~/lp-arb/probe-code`. Reading their code for reuse is fine.
- Closed data: no analysis of recorded Lighter or Polymarket up/down data from 2026-11-28 on, and no P&L on recorded 1h books. The dry run reads the live socket only and reports counts and costs, not outcomes-based P&L.
- Git: new worktree `~/hp1-probe-code`, new branch `research/hp1-probe` from `research/lighter-late-fav`. Push that branch only; never `main`, never `--force`. Before each commit grep the staged diff for `secret|private|0x[0-9a-f]{64}` and inspect any `key` hit.
- Don't rely on background timers; commit as you go.

## What exists
- `lf1/pair.py` and `frozen/HP1_plan.json` (`research/lighter-late-fav` @ d3b7d87): the pair definition and the replay. In the last 15 minutes of an hour the 1h market and the last 15m market settle on the same price. `lo` = the contract with the lower strike, `hi` = the higher. **Up on `lo` plus Down on `hi` pays at least $1, and $2 between the strikes** (1,502 of 1,502 asset-hours in history).
- Lighter live order code from the arb probe: branch `research/lp-arb-probe` (`lp_arb/probe.py`, `docs/probe.md`), venv `~/lp-arb/probe-venv` (lighter SDK 1.1.8; IOCs need expiry 0; SDK 1.1.2 rejects binary market ids). Its measured send → match time was 153 / 161 / 167 ms. Reuse the Lighter client, signing, redaction and reconcile code by importing or copying from that branch; do not rewrite it.
- Credentials (operator-created, SSM, ap-northeast-1, instance role): `/lparb/probe/lighter/{ACCOUNT_INDEX, API_KEY_INDEX, API_KEY_PRIVATE_KEY}`. The operator reports about **$17** in that account. `lp-arb-probe` is stopped (STOP file) and must stay stopped while this runs: both use the same account.

## Build `hp1/probe.py`
**The pair logic must be the frozen one.** Import `lo`/`hi`, cost and fee logic from `lf1/pair.py`; do not copy and modify it. A test feeds the same synthetic books to `pair.py` and to the probe and asserts identical hard triggers.

**Modes.** `--mode dry` (default: live market data, simulated orders, no credentials loaded) and `--mode live` (loads the three parameters with boto3 at start, keeps them in memory only, redacts them from every log line and exception).

**Market data.** Its own read-only socket: for BTC and ETH, the current 1h market and the hour's last 15m market, from T+45 to T+60. Strikes from each market's `start_price` in the events metadata; if either strike is missing, equal, or the 15m start price is not yet published, no trade for that hour.

**Trigger (hard pairs only).** cost = ask(Up, `lo`) + ask(Down, `hi`) + both taker fees (0.01·p·(1−p) each). Trade when cost ≤ `MAX_COST` = **$1.00** and both asks show ≥ 5 shares. Log, without trading, every moment the cost is ≤ $1.02 (kind `near`) so frequency can be counted. No soft pairs: they can lose.

**Execution.**
1. Size 5 shares per leg (read each market's minimum; skip if it is larger).
2. Send both IOC limit orders at the asks seen, as close to simultaneously as the client allows (pre-assigned consecutive nonces; one batch if the SDK supports it). Say in the report which it is and the measured gap between the two sends.
3. Both filled: done, hold to settlement.
4. One leg filled (lone leg): within 1 s, one retry of the missing leg at its fresh ask, only if the pair's total cost stays ≤ $1.00. Otherwise hold the lone leg to settlement and log `lone_leg`. Never sell out.
5. No new attempt in that asset-hour after a lone leg. At most one attempt in flight at a time. No sends in the last 3 s of the hour.
6. After a filled pair, a further attempt in the same asset-hour only on a changed quote ≥ 1 s later and within the limits below.

**Collateral.** Use the arb probe's documented answer for what a Down buy (a sell of Up) locks per contract, and check it against the live account's reported free balance in dry mode if that is readable without keys; otherwise state it as taken from `docs/probe.md`.

**Risk limits (hard-coded constants at the top of the file).**
- Open cost ≤ **$15** in total; skip if the tracked free balance is short.
- Realised loss cap **$5 per UTC day** and **$10 in total**: at either, open nothing more and write the STOP file.
- Stop after **20 attempts** or **14 days**, whichever comes first.
- Kill switch: if `~/hp1-probe/STOP` exists, open nothing new.
- On start (live): query the account's open positions and orders. Anything it did not create (no matching log record) → refuse to trade, log `reconcile_fail`.

**Settlement.** Lighter binaries settle to collateral on their own. After each hour, log both outcomes, the pair's payoff ($1 or $2 per pair-share, or the lone leg's result) and the balance change, and assert payoff ≥ $1 for every completed pair. A completed pair that pays less is `identity_fail`: stop and write the STOP file.

**Logging** to `~/hp1-probe/<UTC date>.jsonl`: `start`, `hour` (strikes, lo/hi), `near`, `trigger`, `order` (send, ack and exchange match times, ids, filled quantity and price, fee charged) per leg, `pair`, `lone_leg`, `retry`, `skip` with the reason, `settle`, `balance` every 60 s, `health` every minute, `error`. Under 5 MB/day. Exit if free disk < 10 GB.

**Tests (fakes only).** Both fill; first fills and second doesn't, with and without a successful retry; neither fills; partial fill; loss caps; attempt cap; kill switch; restart with a foreign position → refuse; missing or equal strikes → no trade; last-3-seconds guard; dry mode never touches SSM; redaction of a planted fake key; identical triggers to `pair.py`.

## Deliverables
- `deploy/hp1-probe.service`: `User=ubuntu`, `WorkingDirectory` = a detached worktree pinned to the reviewed commit, `ExecStart` = the probe venv's python `hp1/probe.py --mode live --out /home/ubuntu/hp1-probe`, `Restart=on-failure`, `StartLimitBurst=3`, `MemoryMax=300M`, `CPUQuota=20%`, `Nice=5`. Not installed or started by you.
- A dry run across at least 3 hour-ends on live data: hours watched, `near` moments and how long each lasted, would-be triggers at $1.00, costs, sizes shown, skips by reason. Counts only.
- `docs/hp1-probe.md`: how it works, limits, the collateral answer, and the operator runbook: (1) confirm `lp-arb-probe` is stopped and the account holds only USDC; (2) pin the worktree, copy the unit, `daemon-reload`, `start` (not `enable` until the first day is reviewed); (3) what to watch in the first hours; (4) how to stop (`touch ~/hp1-probe/STOP`, then `systemctl stop`).
- `reports/tokyo/2026-12-02-hp1-probe.md`: what was built, reused and tested, the dry-run summary, open questions, deviations. State that the probe's own fills land in the recorded books used by the frozen HP1 forward test, and that every order is logged with exchange times so those moments can be identified. Push the branch.

## What the probe is for
It is descriptive, not a pass/fail test: the frozen forward test (dev from 12-05) stays the judge. The probe measures what a replay cannot: whether both quotes can be hit at once, how often one leg is left alone, the real send → match time of each leg, and how often a pair under $1 appears at the quotes.
