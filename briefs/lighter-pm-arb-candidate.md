# Lighter × Polymarket arb above 4¢: holdout pass, live probe fails at Tokyo speed (updated 2026-11-27)

The only rule in the up/down project to pass a registered holdout. Rule frozen 2026-11-12 18:50 UTC (`lighter-binary-options.md`). Holdout read on the Tokyo box on 2026-11-24 (`reports/tokyo/2026-11-24-tokyo.md` §T1, branch `research/overnight-1124-tokyo`); fee-corrected on 2026-11-25 (`reports/tokyo/2026-11-25-tokyo.md` §2, branch `research/lp-arb`). Live probe code: branch `research/lp-arb-probe` (`lp_arb/probe.py`, `probe_vs_paper.py`, `docs/probe.md`).

## Live probe, 2026-11-26 13:16 → 11-27 ~09:00 UTC (5-share clips, Tokyo only) — the number of record for execution
| | 11-26 (678 min) | 11-27 (551 min) |
|---|---|---|
| Lighter IOCs sent / filled | 70 / 61 (**0.87**; paper +500 ms predicted 0.67 on the same triggers) | 58 / 48 (**0.83**; paper 0.55) |
| Lighter fill slippage vs trigger (median) | **0.0¢** | **0.0¢** |
| Hedged pairs | 48, **−2.69¢/share**, −$6.71 | 36, **−0.93¢/share**, −$1.69 |
| Same triggers, live vs paper | −2.56 vs +1.77¢ (35 pairs) | −1.35 vs +2.64¢ (26 pairs) |
| Polymarket hedge price vs Polymarket price at trigger (median) | **+9.0¢** | **+7.5¢** |
| Polymarket fill vs the ask we saw at send (median) | +1.0¢ | +1.0¢ |
| Lighter filled, hedge failed → unwound / held | 13 (−$3.33; 18 sh held to settlement) | 12 (−$2.24; 5 sh held) |
| Realised | −$2.46 | −$3.98 |
| Settlement agreement | all windows | all windows |
Fees as charged matched the model on both venues (Lighter `taker_fee` = millionths of notional; Polymarket 0.05·p(1−p)).

**Reading.** The Lighter quote is the stable side: it fills more often than modelled and at the trigger price. The edge is in the Polymarket price at the trigger, which corrects by 7–9¢ within the ~0.8–1 s it takes to fill Lighter and then send the hedge. Each Polymarket order from Tokyo takes 400–700 ms send→ack (≈ 230 ms London round trip + Polymarket's taker hold); 34 of 57 hedge attempts on 11-27 found no liquidity at the ask we had just seen. Paper and the batch shadow price the hedge from the Polymarket book as seen in Tokyo and so miss this drift (the ~4¢ live–paper gap on the same triggers). This is caveat 2 below, now measured.

**Probe stopped 2026-11-27.** Total realised ≈ −$6.4 at 5-share clips.

**Open hypothesis (untested): Polymarket leg first, from Dublin.** Hit the Polymarket ask at the trigger from Dublin (≈ 5–10 ms to London + taker hold, fresh book), then take the Lighter quote from Tokyo or Dublin (Lighter is stable over ~1 s: 0¢ slippage, 83–87% fill). Unhedged risk moves to the Polymarket leg (Lighter fill ~85%). Testable offline before any build: join Dublin's Polymarket recordings (updown-rec, low latency) with Tokyo's Lighter recordings by exchange time, trigger on Dublin's book, fill Polymarket at the Dublin book + `live` taker hold, fill Lighter at its book ~400–500 ms later; pass bar ≥ +2¢/share on fresh days.

## Rule (unchanged since the freeze)
- BTC and ETH 15m up/down, Lighter binary vs Polymarket, same window.
- Trigger: buying Up on one venue and Down on the other costs more than 4¢ under $1 after both venues' taker fees.
- Lighter leg first: taker, matches 500 ms after the trigger at the trigger price or better. Polymarket hedge 500 ms after that, at its prevailing ask. 5 s pause after a fill. Clip = the smaller displayed size, capped at 200 shares. Held to settlement.

## Holdout result, 2026-11-13 → 11-23, with the fees takers actually paid
Fees from the Dublin trade census: 0.07·p(1−p) on every asset until 2026-11-21 00:03 UTC, then 0.05 BTC / 0.01 ETH; 0.07 extrapolated for the 182 windows per asset before the census began. Lighter 0.01·p(1−p).

| | BTC | ETH |
|---|---|---|
| Fills at 500 + 500 ms | 1,443 (132/day) | 578 (53/day) |
| ¢/share | **+3.60** | **+4.13** |
| $/day [90%] | **+243 [+174, +322]** | **+71 [+28, +127]** |
| At 1 s + 1 s | +$67/day [+7, +135] | +$34/day [−0, +87] |
| Share of $ in the last 2 minutes | 23% | 8% |
| Days positive | 9 of 11 | carried by 11-13 and 11-20 |
| Settlement agreement | 2,097 / 2,097 | |

All four registered criteria still pass. (Registered read with Gamma's fee: BTC +3.46¢, +$305/day; ETH +4.10¢, +$96/day.)

## Robustness (descriptive, census fees)
| Check | BTC 500 + 500 | ETH 500 + 500 | BTC 1 s + 1 s | ETH 1 s + 1 s |
|---|---|---|---|---|
| Pessimistic fill | +3.39¢, +$180/day [+121, +249] | +4.46¢, +$54 [+18, +103] | +1.37¢, +$67 | +2.73¢, +$29 |
| −1.4¢/share live-taker haircut | +2.20¢, +$149 [+89, +217] | +2.73¢, +$47 | **−0.32¢, −$20** | +1.16¢ |
| 5-share clips | **+$19/day** [+13, +26] | +$10 | +$8 | +$5 |
| Post-switch windows only | 285 w, +3.35¢, +$166/day [+83, +258] | 285 w, +1.25¢, +$11 [−13, +46] | | |

## Paper and shadow (running)
- Batch shadow of record (`lp-arb-shadow.timer`, 00:50 UTC). Day 1 (11-25): BTC +3.96¢ on 147 fills, pessimistic +2.74¢, +$132/day [+50, +221]; persistence 0.884 fills / 0.625 per trigger; no kill hit. Earliest 14-day read ~12-09. It measures the market from recorded books, not our execution.
- Paper trader (`lp-arb-paper.service`) from the pinned worktree `~/lp-arb/code` (detached at `df440e0`). On 11-25 the triggers the batch grid also saw earned +4.28¢ (41 pairs); sub-250 ms gaps earned +0.71¢ (36 pairs). The probe adds a +250 ms persistence re-check.
- 66% of the batch shadow's 11-25 dollars came 00:00–11:30 UTC.

## Caveats
1. **ETH is descriptive only.**
2. **Speed is the whole trade** — confirmed live: from Tokyo, the hedge arrives after Polymarket has corrected.
3. Quote persistence per trigger sits near the kill line in the holdout (0.60–0.66); live Lighter fill rates were higher (0.83–0.87).
4. **One counterparty.** Lighter maker 712772 makes 82–84% of Lighter 15m maker volume.
5. **Size.** ~$19/day at 5-share clips even if the edge held.

## Operational notes
- Probe accounts: dedicated Lighter account; the Polymarket funder is the old F7i/poly-maker wallet (keep those bots stopped if the probe restarts). Credentials in SSM `/lparb/probe/*` (ap-northeast-1), read by `donchian-ec2-role`.
- Lighter SDK 1.1.8 in `~/lp-arb/probe-venv` (1.1.2 rejects binary market ids; IOCs need expiry 0 — Stat_Arb's `place_order` sends 28 days).
- Polymarket Data API v1 retired 2026-11-02; positions via `/v2/positions`.
- Polymarket winners are not auto-redeemed: claim in the UI.
