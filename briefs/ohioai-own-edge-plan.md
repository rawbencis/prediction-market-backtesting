# Own up/down edge: from OhioAI to the whole BTC 5m field (main focus from 2026-11-14)

Goal: not just copy OhioAI (0x1292…e5a6) but learn the edge well enough to build our own. Since 2026-11-16 the census shows OhioAI is flat, so the target widened to **whoever is profitable in BTC 5m now**. Background: `ohioai-wallet-dissect.md`, `momentum-shadow.md`. The Dublin retest (`dublin-speed-retest-plan.md`, `dublin-retest-findings.md`) runs in parallel; R-D3 (Binance-futures-triggered BTC 5m taker) goes live small on a second Dublin box from 2026-11-16. **Operator decision 2026-11-16: no R-D3-like (Binance-triggered) analysis on 11-15+ data before R-D3's day-14 read (~2026-11-29).**

## Lead candidate: F7i, BTC 5m improve-maker with alt-book pulls (overnight 2026-11-16 → 17)
Full report on the Dublin box: `~/reports/2026-11-17-overnight.md`; code `~/overnight-wt`, branch `research/overnight-1116`, commit `fe49081` (local only, not yet on GitHub).
- **Mechanism.** Polymarket holds taker orders 50 ms; cancels are not held. ETH/SOL/XRP/DOGE 5m books reprice ~150–200 ms before BTC 5m's after an outside move. So a BTC maker can pull when the alt books move against it, before the snipers' BTC takers match. Polymarket data only.
- **Rule (frozen before holdout).** On a new best UP bid/ask (≥ 5 shares, ≥ 20 s left, spread ≥ 2 ticks), post-only BUY 5 one tick inside the spread on that side; one live order per side. Pull on: someone improves past us; any alt 5m UP mid moving ≥ 0.5¢ against us within 500 ms; 5 s TTL. Hold to settlement. **A** adds own-side imbalance > 0.6 and an opposite-best pull.
- **Numbers.** F7i-B: dev +1.25¢/share, holdout 11-16 **+1.85¢ [+0.99, +2.74]**, 7.4k fills/day, 1 s markout +0.81¢; tokyo latency −0.77¢. F7i-A: holdout +3.52¢ [+0.78, +6.20], 1.0k fills/day. Extra 5 h (11-17 00–05): markout replicated (+0.57¢ dublin vs +0.24¢ tokyo), settle did not (+0.26¢ dublin vs +2.87¢ tokyo).
- **Checks that support it:** placebo pull (wrong sign) is worse than no pull; ETH as target loses; markout falls monotonically dublin → p90 → tokyo; markout positive 39/39 dev hours, 24/24 holdout hours.
- **Review (2026-11-17).**
  - The speed-bought part is the ~+0.6–0.9¢ 1 s markout. Settle P&L is that plus binary noise.
  - The proposed R-D4 bar of settle ≥ +1.0¢ sits above what the mechanism produces, so a real +0.8¢ edge would fail it most of the time. Proposed amendment, to be set before registration: B passes with net ≥ +0.5¢, day-CI lower > 0 and markout ≥ +0.4¢. Add 5 s and 30 s markouts as secondaries.
  - The main untested risk is the phantom order: penny-jumping, post-only rejects, ack and cancel latency, rate limits. Only real orders measure these.
  - At p90 latency the settle edge goes to about 0, so a live bot must hit the median Dublin path (decision ≤ 10 ms after the alt row, cancel landing ≤ 30 ms).
  - Don't add a "skip ≥ 60¢" filter; it was chosen after seeing the holdout.
- **Next:** install the `rd45-eval` timer (recorded-data 14-day shadow, from 11-17), after the criteria amendment. A minimal live 5-share probe with a loss cap is pending the operator's decision.

## Other overnight findings (closed)
- Taker ideas are all dead after fees. At 50¢ a round trip costs ≈ 4.5¢ (2 × 1.75¢ fee + spread):
  - F1 follow/fade prints: follow-on flow exists but moves the mid only 0.2–1¢;
  - F4 sibling 15m;
  - F5 imbalance taker −2.6 to −2.8¢. The imbalance itself is predictive (I > 0.8 → +1.2¢ at 1 s), so it is used as a maker filter.
  - F6 burst fade/follow.
- F2: there is no generic copy flow after prints. The activity stream gives a print's wallet only ~250 ms later, so we can't key on wallets. 4/293 leaders were positive at a 5 s exit, which is noise.
- F6 timing fact: the busiest second is exactly 60 s left, with 87–95% of the taker $ buying the favourite. Not tradable as tested.
- F3 join-maker: positive only with a queue-front assumption. The alt pull lifts join mode to a +0.42¢ markout under pess (needs data).
- Method traps: late-window mid markouts carry survivorship bias (one-sided books), so use settle for late fills. dsim fills a phantom order fully on a through-print; `dsim_strict.py` caps it at the print's size.

## Empirical fair-value map (`fair_map.py`, `b6fcf2a`; Dublin, BTC 5m, 2026-11-14..16, 697 settled windows)
- **No level-based edge for a Dublin taker with this proxy.** Of 72 cells × 2 signals, 1 and 2 had a CI above 0, about chance. Best: futures, 0–2 bp toward the side, 60–30 s left: +4.62¢/share [+1.39, +7.83], 174 windows; not on spot.
- **"Don't" zones:**
  - buying the side slightly behind (−5..0 bp): −3 to −7¢/share;
  - buying the favourite after ≥ 10 bp at 300–120 s left: −4 to −6¢/share.
- The null reflects our crude reference. `0xcca3d4…` (below) profits from the level, so a better reference (Chainlink TWAP, vol-scaled) may still find something.

## Wallet dissection (`act_rec.py fills --summary`)
- **`0xcca3d4…`** (928 fills, +5.04¢/$, win rate 0.972, 100% taker):
  - When Binance was flat in the prior 1 s: +5.5¢/$. After a 2–5 bp jump: −4.7¢/$. **Not a speed trader.**
  - Buys favourites already 2–20 bp ahead.
  - Best with 120–300 s left.
- **`0xb1d304…`, `0x13c621…`:** OOM fixed in `5e37380` (book rows stream per fill hour). **Parked: rerun** under `MemoryMax=800M` (command in the chat of 2026-11-17).

## Census PnL, BTC 5m (`act_rec.py pnl`, 11-14 21:41 → 11-16 ~13:00 UTC, 719 wallets ≥ $5k, ≥ 30 markets)
- OhioAI: rank 218, +0.45¢/$ [−1.8, +3.0].
- Whole market: taker flow −1.25¢/$, maker flow −0.58¢/$. Takers < 20¢ lose −23.6¢/$; makers at ≥ 80¢ make +0.6 to +0.9¢/$.
- Whales are streaks (closed).
- Steady wallets:
  - `0xb1d304…` ≥ 95¢ favourite buyer;
  - `0xcca3d4…`;
  - `0x19b382…` broad taker;
  - `0x13c621…` small buy-only maker (+13.6¢/$).

## Ops state (2026-11-17 13:35 UTC)
- **R-D1 and R-D2 evals fixed and backfilled on Dublin.** They had been OOM-killed nightly.
  - `de8c131`: stream market windows one hour file at a time.
  - `208297b`: momentum rows go to disk per window.
  - `97d83a0`: momentum report reads the result files in chunks; peak ~200 MB.
  - Bugs fixed along the way: momentum-eval evaluated the current day at 00:25 and kept the truncated file; the report's per-config table was always empty (`G.mode` is a DataFrame method).
  - Both units now have `MemoryMax=900M`. Tonight's timer runs are the first unattended check.
- **R-D1 (11-14 partial .. 11-16):** 740 fills over 3 days, net −0.96¢/share, day-bootstrap mean −1.74 [−4.52, +1.04]. By day: −6.88 / +1.47 / +0.19. Colo vs tokyo uplift ≈ 0 ($/day −0.32 / +2.33 / +0.12, all CIs span 0). RUNNING. The CI upper bound is already about at the +1.0¢ kill line, so it is likely to be killed at day 14 unless days improve.
- **R-D2:** `bo-2026-11-16.csv` written (backfilled 11-17 09:25 UTC).
- **feeds-rec** leaks ~32 MB/h. MemoryMax raised 500 → 900M on 11-17 ~08:35 UTC, so the next OOM is around 11-18 03:30 UTC. The leak is not fixed.
- **The Octopus Dublin paper shadow has had BUYs blocked since 11-14 18:18** (watchlist > 96 h). It needs a byte-for-byte copy of Tokyo's `watchlist.json` (base64 command in the chat of 11-17). Tokyo's own watchlist expires 11-18 11:34 UTC.
- `~/rd3-res/loop.log`: chowned to ubuntu on 11-17.
- `~/lighter-flips` had an untracked `breakout_shadow.py`, identical to `1ab46aa`; it was moved to `~/breakout_shadow.py.pre-de8c131`.

## Discipline
Every rule is frozen before its data is read and gets its own 14-day shadow with pass/kill criteria. Heavy analysis on the recorder box runs one job at a time under `systemd-run --user --scope -p MemoryMax=800M`.

## Infrastructure
- Recorders and census: `updown-rec` (Tokyo, Dublin), `updown-act` census (Dublin), `feeds-rec` (Dublin).
- Tools: `act_rec.py top | pnl | profile | fills [--summary]`, `fair_map.py`, `ohioai_match.py`, `ohioai_copy.py`.
- Code: `rawbencis/prediction-market-backtesting`, branch `research/shadow-trades` (latest `97d83a0`; `research/breakout-shadow` points at the same commit).
