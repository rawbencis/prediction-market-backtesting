# Up/down research ledger: final assessment (2026-11-24, updated 12-02)

Index of everything tested on Polymarket 5m/15m crypto up/down markets and the venues beside them. Sources: the project docs, the project chats, and the reports on GitHub (`rawbencis/prediction-market-backtesting`: `research/overnight-1124-dublin`, `research/overnight-1124-tokyo`, `research/dublin-1125`, `research/lp-arb`, `research/lp-arb-probe`, `research/ladder-tp`, `research/pf1-export`, `research/pf1`, `research/m2-tail`, `research/pascal-lighter`, `research/lighter-trend-ladder`, `research/lighter-late-fav`, `research/hp1-probe`, `research/rd3-tail`).

## 1. Verdict

1. **Polymarket 5m/15m crypto up/down alone: closed at our speed.** About 30 strategy families, no rule clears +1¢/share net out of sample. The book prices the level of BTC, recent outcomes and the final minute; every resting order pays 0.3–1.5¢ in the first second; every taker rule pays the spread plus first-second adverse selection. Latest additions: favourite ladder with per-rung take-profit, 11,232 cells, all negative; OhioAI late tail buys and the final-minute tail grid (M2), no cell qualified (§5). The registered R-D3 read (12-01) is "not passed": the simulated +3.73¢ is not a latency edge and the live probe contradicts its fill model. Two late-tail cells from it are frozen for a holdout read on or after 12-14 (§4).
2. **The one cross-venue candidate fails live from Tokyo.** Lighter × Polymarket arb > 4¢ passed its registered holdout (BTC +3.60¢/share, +$243/day) and its first shadow day (+3.96¢). The live probe at 5-share clips (11-26/27) lost: pairs −2.69 / −0.93¢/share, 25 hedges failed, ≈ −$6.4 total. Lighter legs filled 83–87% at 0¢ slippage; the Polymarket hedge paid 7.5–9¢ more than the Polymarket price at the trigger, because it lands ~1 s later. The edge sits in a Polymarket price that corrects within a second. Last test (PF1, Polymarket leg first from Dublin): dev pick frozen at +1.36¢, but ~+0.4¢ on clean books; holdout read on/after 12-05, expected to fail. Details: `lighter-pm-arb-candidate.md`.
3. **Every wallet we copied or dissected loses its edge out of sample.**
4. **Lighter 15m alone: closed.** The fast-pull maker (L1) failed its holdout even at premium latency (−1.96¢/share). The trend ladder (TL1), the late favourite (LF1) and the cheap side (CS1) closed at dev. One structural idea is left on Lighter: the hour-end pair between the 1h market and the hour's last 15m market (HP1), which paid ≥ $1 on 1,502 of 1,502 asset-hours; forward plan frozen, live probe built, no pair under $1 seen in 10 dry-run asset-hours.
5. **Pascal × Polymarket: closed on dev (12-01).** No cell reached 10 attempts a day (the busiest made 2.0). One taker-pair attempt in 3 days, unfilled; the hedged maker lost 0.6–1.0¢/share on 8 fills. Pascal's books copy Polymarket's and its volume is $9K–30K/day in the recorded markets. The holdout is not run.
6. **Open questions with recorders:** 1h/4h TWAP-settled series (Dublin), one-touch market making (Tokyo, frozen rule 11-26), Lighter 1h and HP1 (Tokyo).

## 2. What the evidence says

1. **Prices are calibrated.** Win rates match the ask within 1–2 points by price and time left. Streaks, momentum and distance from the strike add nothing to the opening mid. On Lighter 15m the favourite is overpriced at the ask (−1.3 to −5.4¢ on tight books) and the 20–40¢ side slightly underpriced (+2.3¢ on a 10 s snapshot), but a rule that must take the first touch keeps +0.65¢.
2. **Resting fills are adversely selected everywhere.** Joined bids lose 1.1–1.4¢ in the first second; deeper bids lose more; Lighter's book is worse. A take-profit doesn't change that: it turns the loss into many small wins and a few large losses (ladder study: 82–93% hit rate, still negative). On Lighter, pulling on a Binance move turns the 5 s markout positive only with 0 ms cancels (101 of 288 cells at D = 0, 0 of 288 at D = 300), and the edge is gone by 30 s and at settlement.
3. **The real edges are speed and queue edges**, and Polymarket's taker delay protects its makers. Live: Polymarket orders from Tokyo were acknowledged 400–456 ms after send, which implies ~320 ms between arrival in London and the match — enough for makers to pull a stale quote. Competing takers also take the same shares within ~100 ms.
4. **Fees:** 0.07·p(1−p) on every crypto up/down market until 2026-11-21 00:03 UTC; then 0.05 BTC 5m/15m, 0.01 other crypto. Lighter 0.01·p(1−p) (confirmed on live fills). Maker rebates are tiered from $200k 30-day weighted volume and pay 3–15% of taker fees — at most ~0.2¢/share, never enough to rescue a resting strategy. Pascal taker 0.02·p(1−p) on most markets (0.01 on 44), maker rebate 25% (50% on those 44).
5. **Small samples reversed repeatedly.** Only frozen rules read once on fresh data count. Latest case: L1's dev pick +3.50¢/share, holdout −1.96¢.
6. **A mirror that lags is not an arb.** Pascal's quotes follow a clean Polymarket move of ≥ 2¢ with a median lag of ~0.5 s (57% still stale at 200 ms), but the stale touch sits ≥ 1¢ through the new Polymarket mid only ~9 times a day across all markets, before ~1¢ of combined fees. In-play sports gaps are prices that already moved (−3 to −18¢/share).
7. **Chainlink's 1 s candles are smoothed:** volatility from 120 s returns is 5.8× the 1 s figure per √s. Any fair value built on 1 s Chainlink returns is ~6× overconfident near expiry (found in LF1).

## 3. Candidate status: Lighter × Polymarket arb > 4¢ (BTC)

| | |
|---|---|
| Holdout 11-13..23 | Pass: +3.60¢/share, +$243/day [+174, +322] at 500 + 500 ms |
| Shadow (registered, from recorded books) | Day 1 (11-25) +3.96¢, pessimistic +2.74¢, no kill; 14-day read ~12-09 |
| Live probe, Tokyo, 5 shares (11-26/27) | Lighter-first: pairs −2.69 / −0.93¢/share; 25 failed hedges; ≈ −$6.4. Stopped 11-27 |
| Why | Polymarket price at the trigger corrects 7.5–9¢ before our hedge matches (~1 s after the trigger from Tokyo) |
| PF1 (Dublin, Polymarket first) | V0 passed narrowly after the amendment (measured latencies, competitor term). Dev pick frozen (`frozen/PF1_pick.json`, f4658ec): threshold 6¢, L 0, timing (a), M 1¢ → +1.36¢ per attempted share, $3.68/day at 5 shares. $25 of the $37 dev P&L comes from stalls in Dublin's Polymarket feed; on clean books +0.4–0.5¢. Validation 11-25..27: +0.41¢. Holdout 11-28..12-04, read on/after 12-05; pass needs ≥ +2¢ also on clean books (book age ≤ 2 s). Expectation: fail |

## 4. Open, not candidates

| Question | Status | Next |
|---|---|---|
| Lighter hour-end pair (HP1): Up on the lower-strike market + Down on the higher, 1h vs the hour's last 15m, cost ≤ $1 after fees | Identity 1,502 / 1,502 asset-hours (10-27..11-27), pays $2 on 41%. In history 19 of 408 pair-capable 1h prints could be completed under $1, from 4 hours. Plan `frozen/HP1_plan.json` (d3b7d87): dev = first 8 full days from 12-05, holdout = next 8. Live probe built (`research/hp1-probe`, dry by default, 5-share IOCs in one batch, unit not installed); dry runs: no cost ≤ $1.02 in 10 asset-hours | Operator decides on live mode (`brief-1202-hp1-live-probe.md`); forward dev read ≈ 12-13, if disk allows |
| Late tail from R-D3 (R3T): Binance-triggered taker, 60–120 s left, seen ask 10–20¢ / 20–30¢, hold 150 ms | Frozen `frozen/R3T_pick.json` (`research/rd3-tail`): dev +7.35¢ [+3.2, +11.7] and +12.30¢ [+6.8, +17.9], 502 / 403 fills. Same simulator that said 74% fills and +3.7¢ where the Tokyo live probe got ~12% and −21.8¢ | Holdout = first 14 full days from 11-30, read once on or after 12-14. A pass justifies only a 5-share probe from dublin 2 |
| Lighter 1h up/down (TL1H) | Recorder on Tokyo since 11-29 23:01 UTC; plan `frozen/TL1H_plan.json`: dev 11-30..12-20, holdout 12-21..01-10. ~$11K/day, ~10 shares deep. Lighter 1h settles end-vs-start, Polymarket 1h on TWAP: not a $1 pair | Dev read after 12-20, if disk allows |
| 1h / 4h up/down (Chainlink TWAP, from 11-18) | `hourly-rec` on Dublin since 11-24; plan `frozen/H1_plan.json` | Dev read ~12-16, holdout ~12-30 |
| One-touch market making | `onetouch-shadow` on Tokyo since 11-25 15:15 UTC. Rule frozen 2026-11-26 in `onetouch-mm-shadow.md`: early kill ≥ 12-02 (≤ −2¢/$ with upper bound < 0, ≥ 20 levels); main read ≥ 12-16 (≥ +1¢/$ with lower bound > 0, ≥ 50 levels). First 4 h live: realised spread +$159 offset by −$159 marked inventory; ~94% of buys look picked off | Early-kill check now due. Stops at 15 GB free (see Tokyo disk, §6) |
| Forward watch `0xc387c2a4` BTC 15m | Frozen `D1b_c387_watch.json` | Read once after 12-07 |
| Registered reads R-D1, R-D2, R-D4, R-D5, fav-hedge A | Commands in `reports/dublin/2026-11-25-dublin.md` §4.2. No result seen as of 12-02 | Due |

## 5. Archive

| Family | Data | Result | Doc |
|---|---|---|---|
| **Pascal × Polymarket forward test (PX-A taker pair, PX-B Pascal maker hedged on Polymarket, PX-C basket)** | Tokyo recorder, dev 11-28..30, 150 markets, 18 cells | **No pick: max 2.0 attempts/day (bar 10).** PX-A: 1 attempt, unfilled. PX-B at ±1¢: 6 fills, −0.98¢/share [−1.45, −0.61]; at ±2¢: 2 fills, −0.60¢. PX-C: 0. In-play sports: −3 to −18¢/share. Closed on dev; holdout not run | `brief-1127-pascal-lighter.md`, `reports/tokyo/2026-11-27-pascal-lighter.md` (§PX dev read), `frozen/PX_pick.json` |
| **Pascal × Polymarket, census and history (P1, P2)** | Snapshot 11-27, 3,379 mapped markets; 5,065 Pascal trades since 06-23 | Capacity gate fails: 4 markets ≥ $1K/day (gate 10), $12.3K/day in total, top 20 = 96%. 0 gaps > 1¢ after fees bar one 16-share quote. A maker at Polymarket ± 3¢: +0.51¢/share at 10 min on ~210 shares/day (≈ $1/day). One MECE event, buy-all $1.028. No crypto up/down on Pascal | same report |
| **Lighter late favourite (LF1) and cheap side (CS1)** | Tokyo, 15m, dev 11-11..20 | LF1: 0 of 186 cells ≥ +1.5¢; pooled fair-value cells −2.5 to −5.0¢ (fair value 6× overconfident, §2.7). CS1: +0.65¢/share [−0.95, +2.36] on 1,626 fills, under the +1¢ bar. Both closed at dev | `brief-1201-lighter-late-fav-pair.md`, `reports/tokyo/2026-12-01-late-fav-pair.md` |
| **R-D3 registered read (Binance-triggered BTC 5m taker)** | Dublin, 14 settled days 11-15..29, 31,814 simulated fills | Numeric bars pass (+3.73¢ [+3.21, +4.40]) but "Tokyo clearly worse than Dublin" fails (Tokyo +4.16¢), so **not passed**. Net barely moves with the hold (50 → 320 ms: +4.13 → +3.77¢): not a latency edge, and the live probe contradicts the fill model | `brief-1130-rd3-tail.md`, `reports/dublin/2026-11-30-rd3-tail.md` |
| **Lighter fast-pull maker (L1)** | Tokyo, BTC/ETH 15m, dev 11-11..20, holdout 11-21..27, 288 cells per asset | Frozen pick (BTC, Polymarket mid ± 2¢, pull ≥ 1 bp/250 ms, 0 ms cancel): dev +3.50¢, **holdout −1.96¢/share** [−7.9, +4.0], 3/7 days; 5 s markout +1.98¢, 30 s −0.74¢. Premium quota ≈ $51/day on top. Closed | `reports/tokyo/2026-11-27-pascal-lighter.md` |
| **Trend ladder on Lighter 15m (TL1)** | Tokyo, dev 11-11..20, 4,860-cell grid | 0 of 1,020 cells with ≥ 150 fills nets +1¢; best lower bound −7.6¢; tight-book favourites −1.3 to −5.4¢ at every ask band. Closed at dev, holdout not opened | `brief-1130-lighter-trend-ladder.md`, `reports/tokyo/2026-11-30-lighter-trend-ladder.md` |
| **OhioAI late tail buys, final-minute tail grid (M2)** | Dublin, 11-14..23 | No cell qualified. Closed | `brief-1127-m2-tail.md`, `reports/dublin/2026-11-27-m2-tail.md` |
| **Lighter × Polymarket arb, live probe from Tokyo (Lighter first)** | 11-26/27, 84 pairs, 128 Lighter IOCs | −2.69 / −0.93¢/share; 25 failed hedges; ≈ −$6.4 | `lighter-pm-arb-candidate.md` |
| **Favourite ladder + per-rung take-profit (LT1)** | Dublin, 11-14..23, 864 ladders × 13 side models, BTC 5m/15m | 11,232 dev cells all negative under `pess`; best −1.69¢; side models 46–52% hit; closed at dev | `brief-1126-dublin-ladder.md`, `reports/dublin/2026-11-26-ladder-tp.md` |
| Same-token maker round trip | Jun–Jul, 1,736 configs | −$153 dev / −$63 holdout | `same-token-walkforward-findings.md` |
| Favourite-flip maker | Jun–Jul | 0 of 1,064 cells above 0 | same |
| BTC spot overlay; fixed-time taker calibration | Jun–Jul | No information beyond the mid | same |
| Paired-token gap | Jun–Jul | Taker $0.49/day; maker configs negative | `paired-token-gap-scan.md` |
| Cross-asset pairs | Jun–Jul | 176 configs negative | `cross-asset-pair-study.md` |
| Martingale both sides | Jun–Jul, ~36k configs | Passes only under queue-front fills | `martingale-both-sides.md` |
| Two-sided quoter v1 / v2 | Oct | Best −1.27¢/$ | `two-sided-wallet-pnl.md` |
| Lead-lag fair-value taker | Jun–Jul | +$440 → −$26 at 250 ms | `btc-lead-lag-study.md` |
| OhioAI copy | Sep–Nov | Fails after delay | `ohioai-wallet-dissect.md` |
| R-D3 Binance-triggered taker, live from Tokyo | 196 attempts | 13 fills, −$22.96 | `rd3-live-tokyo.md` |
| R-D1 momentum taker; R-D2 late breakout | Dublin shadow; Jun–Jul | −0.96¢; latency-bound | `ohioai-own-edge-plan.md`, `late-breakout-shadow.md` |
| F7i live probe; live makers `f7i` / `bid` / `vol` / `bid40` | ~1,500 orders/fills | 0.00 markout; ~−1.4¢/share | `f7i-registration.md`, `fee-change-nov-2026.md` |
| BTC 15m, 12 families; 15m Donchian MM | 11-14..17; 648 windows | 0 of ~216 cells; 23 holdout runs ≤ 0 | `overnight-15m-report.md`, poly-maker `feat/mm-edge-recovery` |
| Candle count; reversal dip; bet-again | 48,926 / 17,343 windows | Priced; −2.8 to −3.5¢ | `candle-count-study.md`, `reversal-dip-study.md` |
| Bids below the best bid; run-confirm buy | Jun–Jul | −2.4 → −3.0¢; negative 500 ms later | `overnight-1124-plan.md` |
| Fav-hedge; sibling 15m/5m; late dump | various | No edge at live speed | `dublin-retest-findings.md`, `overnight-15m-report.md` |
| Alt join-maker and taker at the new fees | 11-14..23 | −1.3 to −4.1¢; 0 of 97 cells | Dublin report D3 |
| Level map; final-minute favourites; Coinbase/Deribit lead; regime blocks | Nov, Jun–Jul | All fail | Dublin D2/D4/D5, Tokyo T3 |
| Profitable wallets out of sample; `0x239e726f` queue edge | 11-14..23 | None above 0; ~8 ms race | Dublin D1, §1 |
| Two legs that never communicate | 1,925 windows | 0 of 84 dev cells; holdout −2.4 to −7.5¢ | Tokyo T2 |
| Lighter flip maker / hedged maker / stale-quote taker | 11-11..12 | All fail | `lighter-flip-maker.md`, `lighter-binary-options.md` |
| Myriad; GitHub "HFT bot"; latency engineering | — | Too thin; a stub; 1–3 ms of ~193 | `myriad-venue-check.md`, chats |

**Reopen an archived family only if the market changes:** Polymarket's NEX engine (sandbox since 11-13, conditional mid-December switch-over) — especially if it shortens or removes the taker delay; a fee change; a new venue; Pascal volume above the capacity gate ($10K/day in mapped markets, ≥ 10 markets at ≥ $1K) or a Pascal rewards programme that pays for volume.

## 6. Housekeeping

**Tokyo (live money beside research; never touch Octopus, poly-maker, superscalper, polyparrot, agent-zero)**
- Running: `lp-arb-paper` (pinned worktree `~/lp-arb/code`, detached at `df440e0`), `lp-arb-shadow.timer` (00:50 UTC), `onetouch-shadow` (`--min-free-gb 15`, memory at its 600M cap — raise to 900M at next restart).
- Running inside tmux until their units are installed: `pascal_rec.py` (`tmux -L research`, session `pascal`, window `rec`; unit `deploy/pascal-rec.service`; data `~/pascal-data/rec`, 145–191 MB/day) and the Lighter 1h recorder (session `tl1`; unit `deploy/lighter-1h-rec.service`). A tmux or box restart stops both. **The Pascal recorder has no research use left** (PX closed on dev); it is kept only by the operator's choice.
- `~/lighter-shadow/lighter_rec.py` (15m) has no disk guard: it writes until the disk is full.
- HP1 live probe: built, not started (`deploy/hp1-probe.service` not installed; runbook `docs/hp1-probe.md` on `research/hp1-probe`).
- Worktrees: `~/pascal-lighter`, `~/trend-ladder`, `~/late-fav`, `~/hp1-probe-code`.
- **Disk:** 58 GB free on 12-01 15:11 UTC after ~27 GB was freed that hour (31 GB at 14:15). Net burn 7–8 GB/day, so the 20 GB floor (Pascal and Lighter 1h recorders stop) arrives ≈ 12-04 to 12-06, before HP1's first forward day (12-05) completes its 8 dev days. Large writers: `onetouch-shadow`, `dolphin-v2` WS capture (≈ 3.8 GB/day), `poly-smart-flow` sqlite, `shadow_rec.py` (≈ 1.1 GB/day). Candidates to prune: `books.sqlite3` (29 GB, stale since 11-04) if still there, `~/shadow-rec` days already in `~/archive/shadow-rec`.
- Stopped: `lp-arb-probe` (STOP file in `~/lp-arb/probe/`; code in worktree `~/lp-arb/probe-code`, branch `research/lp-arb-probe`, venv `~/lp-arb/probe-venv`, SDK lighter 1.1.8 / py_clob_client_v2 1.2.2). Probe credentials in SSM `/lparb/probe/*`; the Polymarket funder is the old F7i/poly-maker wallet; claim winnings in the UI.
- `needrestart` set to list-only (`/etc/needrestart/conf.d/90-trading-box.conf`) after unattended upgrades restarted services 11-26 06:54 UTC. Check `sudo needrestart -b` weekly and restart by hand.
- tmux: always `-L research` (Agent Zero owns the default server). Start sessions with `claude --settings ~/overnight-settings.json --permission-mode auto`.
- Holdout recordings 11-11..23 archived to `~/archive/shadow-rec/`.
- Polymarket Data API v1 retired 2026-11-02: check any bot still calling it.
- Polyparrot logs its Telegram bot token via httpx INFO: revoke the token, redact logs (fix prompt given 11-26).

**Dublin (recorders)**
- Running: `updown-rec`, `updown-act`, `feeds-rec` (retention drop-in), `hourly-rec`. "System restart required" pending: set `needrestart` list-only too; reboot only after ~12-07.
- Dublin's Polymarket feed has silent stalls (no rows, no drop marker, up to minutes). Any replay must drop matches on books older than 2 s (found in PF1).
- `~/overnight-settings.json` created 11-27 (also denies `~/.bash_history`). An API key was seen in `~/.bash_history`: rotate it, clear the history.
- Archive script from 12-03 (`--protect 2026-11-24..2026-12-08`); `--no-pmbook` after 12-07. The R3T holdout needs 11-30..12-13 kept.

**Box-to-box transfers:** the operator doesn't SSH from the laptop. Move data through an orphan `data/*` branch on the private poly-maker repo (`data/pf1-export` holds the Lighter BTC 15m export 11-14..27; delete after use).

## 7. Order of work

1. **Tokyo disk before ≈ 12-04:** free space, or the Lighter recorders (HP1, TL1H) and one-touch stop.
2. One-touch early-kill check (due); remaining registered reads on Dublin.
3. HP1: operator decision on the live probe; forward dev = 8 full days from 12-05.
4. PF1: holdout export 11-28..12-04 on 12-05 (Tokyo `~/pf1-export`), read after, with the clean-book criterion.
5. `0xc387c2a4` watch after 12-07; Dublin reboot and `--no-pmbook` after 12-07; arb shadow read ~12-09.
6. R3T late-tail holdout on or after 12-14.
7. H1 (1h/4h) dev ~12-16, holdout ~12-30; one-touch main read ≥ 12-16 if it survives; Lighter 1h (TL1H) dev after 12-20.
8. NEX: watch for the switch-over and whether the taker delay changes.
