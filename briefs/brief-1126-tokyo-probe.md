# Tokyo brief 2026-11-26: live probe executor for the Lighter × Polymarket arb (BTC 15m)

You are a build session on the Tokyo box. You write and test code. **You never trade, never read credentials, and never start the live service.** The operator does that. Read the whole brief first.

## Hard rules
- Start under the deny list: `claude --settings ~/overnight-settings.json --permission-mode auto` inside `tmux -L research new -s probe`.
- Never run `aws ssm`, never read `.env`, wallet files or anything under `/lparb/probe` values. Never print, log or commit a key. Tests use fakes; dry-run mode must never call SSM (assert this in a test).
- No `sudo`, no `systemctl`. Write unit files and print the operator commands.
- Don't touch running processes: Octopus (`~/releases`, `tentacle_ws`), poly-maker live, `/home/polymaker`, agent-zero / `a0-cli`, `lp-arb-paper`, `lp-arb-shadow`, `onetouch-shadow`, the shadow recorder. Reading other repos' code for reuse is fine.
- Git: in `/home/ubuntu/lp-arb/code`, new branch `research/lp-arb-probe` from `research/lp-arb` (`df440e0`). Push that branch only; never `main`, never `--force`. Before each commit: `git diff --cached | grep -iE 'key|secret|private|0x[0-9a-f]{64}'` must show nothing sensitive.
- Don't rely on background timers or `sleep` loops surviving; commit as you go.

## What exists
- `lp_arb/paper.py` + `frozen/t1_lighter_pm_arb.json`: the frozen rule, running live in paper as `lp-arb-paper` (keyless). Trigger: pair cost after fees < $1 − 4¢; Lighter leg taker at +500 ms if the quote is still displayed; Polymarket hedge at the prevailing ask +500 ms after the Lighter fill; 5 s pause; hold to settlement.
- Paper so far (11-25, 10.8 h): 132 triggers, 72 hedged pairs, +1.77¢/share, 31 of 72 pairs losing (hedge slippage).
- Credentials (operator-created, SSM SecureString / String, region ap-northeast-1, readable by the instance role `donchian-ec2-role`): `/lparb/probe/lighter/{ACCOUNT_INDEX, API_KEY_INDEX, API_KEY_PRIVATE_KEY}` (a dedicated Lighter **sub-account**, standard tier, ~$50), `/lparb/probe/polymarket/{PRIVATE_KEY, FUNDER, SIGNATURE_TYPE}` (a dedicated Polymarket account, ~$40).
- Code to reuse, not rewrite: Lighter signing and order code in the `Stat_Arb` repo (used by the xsmom service on Lighter); Polymarket order code from the R-D3 live taker run on this box and from `poly-maker`. Confirm which Polymarket client version they use and that it matches the current CLOB (orders are rejected if the client is out of date); if they differ, use the newest working one.

## Build `lp_arb/probe.py`
**Triggers must be identical to the paper trader's.** Import the trigger and check logic from `paper.py`; do not copy and modify it. A test replays a recorded paper log and asserts the probe fires on the same trigger ids.

**Modes:** `--mode dry` (default: real market data, simulated orders, no credentials loaded) and `--mode live` (loads the 6 parameters from SSM with boto3 at start, keeps them in memory only, redacts them from every log line and exception).

**Sizing per trigger:**
- Polymarket rules: `min_order_size` (read it from the book, usually 5 shares) and a $1 minimum for marketable orders. Lighter: read the binary market's minimum size from its market config.
- Clip q = max(5, Lighter min, ⌈$1 / Polymarket hedge price⌉), rounded to the venues' size steps.
- Skip (and log `skip` with the reason) if q > Lighter displayed size at the check, if either leg would cost more than $10, or if the tracked free balance on either venue is short.
- Collateral: find out from Lighter's docs or API what a sell of a binary locks (1 − price or 1.00 per contract) and use the real number in the balance check. Put the answer in the report.

**Execution:**
1. At +500 ms, if the paper check says the quote is displayed: Lighter IOC limit at the trigger's Lighter price, size q.
2. On a confirmed Lighter fill of f shares: Polymarket FAK buy of the complementary token, size f, worst price = min(0.99, best ask + 0.03).
3. If the hedge is short, retry at the fresh ask + 0.03 up to 3 times within 2 s. If still short, unwind the unhedged Lighter remainder with an IOC at the best available price and log `unhedged` with the loss.
4. Never more than one unhedged leg at a time; no new trigger while one is open.

**Risk limits (hard-coded constants, top of file):**
- Daily realised loss cap $10 per UTC day → stop opening pairs until the next UTC day, keep logging.
- Total open cost ≤ $30 on Polymarket and ≤ $40 on Lighter.
- Kill switch: if `/home/ubuntu/lp-arb/probe/STOP` exists, open nothing new; finish any hedge in progress.
- On start (live): query both accounts' open positions and orders. If there are positions it didn't create (no matching log record), refuse to trade and log `reconcile_fail`.

**Settlement:** Lighter binaries settle to collateral on their own; confirm and log it. Polymarket winners must be redeemed: reuse an existing redeem implementation from your repos if one exists. If not, log unredeemed winners each window (`redeem_due`) so the operator can claim them in the UI, and say so in the report.

**Logging** to `~/lp-arb/probe/<UTC date>.jsonl`, same record kinds and ids as the paper trader plus: order sent/ack/fill timestamps (exchange and local), order ids, filled qty and price, fees actually charged, hedge attempts, unwinds, skips, balances every 60 s, `pnl_usd` per pair. Never log a key or signed payload.

**Tests (fakes only):** Lighter fill / no fill / partial; hedge success / short / fail → unwind; loss cap; kill switch; restart with a foreign position → refuse; sizing at Polymarket prices 0.04, 0.20, 0.66; dry mode never touches SSM; redaction (a planted fake key never appears in logs).

## Deliverables
- `deploy/lp-arb-probe.service`: `User=ubuntu`, `ExecStart=/usr/bin/python3 lp_arb/probe.py --mode live --out /home/ubuntu/lp-arb/probe`, `Restart=on-failure`, `StartLimitBurst=3`, `MemoryMax=400M`, `CPUQuota=25%`, `Nice=5`. Not enabled by you.
- A dry run of at least 60 minutes against live market data with a summary: triggers, would-be clips, skips by reason, comparison with the paper trader's triggers over the same minutes.
- `docs/probe.md`: how it works, limits, the Lighter collateral answer, the redemption answer, and the operator runbook:
  1. `sudo cp deploy/lp-arb-probe.service /etc/systemd/system/ && sudo systemctl daemon-reload`
  2. `sudo systemctl start lp-arb-probe` (not `enable` until the first day is reviewed)
  3. what to watch in the first hour, how to stop (`touch ~/lp-arb/probe/STOP`, then `sudo systemctl stop lp-arb-probe`)
- `reports/tokyo/2026-11-26-probe.md`: what was built, reused, tested, the dry-run summary, open questions, deviations. Push the branch.
