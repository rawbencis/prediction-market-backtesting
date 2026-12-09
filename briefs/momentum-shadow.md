# Momentum taker (OhioAI-style): live shadow test + OhioAI millisecond match

**Status (2026-11-14):** built and recording on **two boxes**:
- **Tokyo:** the existing box, ap-northeast-1.
- **Dublin:** new from 2026-11-14 09:22 UTC, eu-west-1, c7i.large, `i-0ab128a217f560f6f`, Elastic IP 54.73.242.206.

The rule was frozen before any shadow data was read with it. The count starts on **2026-11-14**.

Background: `ohioai-wallet-dissect.md`. OhioAI makes about $20–25k/month taking the side that Binance spot has just moved toward.

## Rule (frozen 2026-11-14)
- **Decision grid:** every 50 ms on the recorder clock, using the Binance price as received by then.
- **Signal:**
  - mom = 1e4 · ln(S(t) / S(t − WIN)).
  - Side UP if mom ≥ M; DOWN if mom ≤ −M.
  - Only while 30–300 s are left in the window, and only if that side's ask as seen is 0.20–0.80.
- **Order:** FAK buy 5 shares, limit = seen ask + CAP. It fills at the ask standing when it matches, if ≤ limit and ≥ 5 shares show.
- **Timing:** exactly the `shadow_eval` scenarios.
  - `tokyo` = *this box*: sees a d50-old book, lands d10 + 10 ms + taker hold. On the Dublin box this row is a Dublin bot.
  - `colo-0/10/20` likewise.
  - Taker hold is 50 ms.
- **Modes:**
  - `first`: first fill per market.
  - `multi`: 10 s cooldown, at most 5 fills per market.
- **Grid (exploratory):** M ∈ {1, 2, 3, 5} bp; WIN ∈ {2, 5} s; CAP ∈ {2, 5}¢; spot / USD-M signal; 5 assets × 5m/15m.

## Primary (the only pre-registered test)
BTC 5m, spot signal, `tokyo` (this box), M = 2 bp, WIN = 5 s, CAP = 2¢, first fill per market. Read on both boxes; Tokyo is the registered one.
- **Pass:** ≥ 14 settled days, ≥ 500 fills, net ≥ +1.0¢/share, and day-bootstrap 90% CI lower bound > 0.
- **Kill:** CI upper bound < +1.0¢ after 14 days.
- An exploratory row that looks good needs its own fresh 14 days with its rule frozen first.

## Trade capture and OhioAI match
- `shadow_rec.py` records Polymarket `last_trade_price` for both tokens to `tr-HH.bin`: exchange ms, token, taker side, price, size, fee bps, transaction hash. Disable with `--no-trades`.
- **One websocket per token** (`--split token`, default since 2026-11-14): UP books + UP trades on one socket, DOWN trades on another.
- `ohioai_match.py` joins the wallet's v2 activity to trade prints by transaction hash. For each fill it reports:
  - exchange match time (ms) and Polymarket's block-timestamp lag;
  - price paid vs the ask just before, and that ask's age;
  - the Binance path toward the side over the 10 s before the match, and the time since half the move;
  - when our M = 2 bp rule would have fired and landed, relative to their match. **Negative means we'd have landed first.**

## Recorder latency: findings
| Setup | Polymarket→recorder p50 / p90 / p99 | > 1 s late | Binance spot lag |
|---|---|---|---|
| Tokyo, one socket per window, about 12 services (2026-11-13) | 113–186 / 1.4–8.7 s / 9–31 s | 11–31% every hour | 3–5 ms |
| Tokyo, one socket per token (2026-11-14 00:00–08:44, 8.5M rows) | 116 / 278 / 3,208 ms | 3.7% (BTC 8.6%, others 0.1–0.5%) | 3–5 ms |
| **Dublin, one socket per token** (first minutes) | **9 / 23 ms** (p10 8) | – | 108–111 ms |

- **Cause of the Tokyo tail:** throughput of a single long Tokyo↔London TCP stream, not CPU. The delay grew with each socket's age and the book's update rate while the box sat about 89% idle. Splitting per token fixed ETH/SOL/XRP/DOGE but not the BTC Up-token book.
- **Polymarket order server connect time:** Dublin 1.6–3.1 ms, Tokyo about 240 ms.
- **Binance→order path for a lead-lag taker (estimate):**
  - Tokyo: about 3 ms to see Binance, plus about 120 ms to London, plus a 50 ms hold, ≈ 175 ms.
  - Dublin: about 109 ms to see Binance, plus about 2 ms, plus 50 ms, ≈ 160 ms.
  - Dublin is also the only box with a fresh BTC book.
- **Geoblock:** UK (eu-west-2) is close-only on website and API, so a London box can't open orders. Ireland and Japan are close-only on the website only, with the API not restricted. `/api/geoblock` returns `"blocked": true` from both Dublin and Tokyo; it reflects the website status.
- **Polymarket co-location** in eu-west-2 exists for market makers and individual traders on their own accounts. Worth asking about once the Dublin numbers show how much speed is worth.
- **Frozen new-box rule** (Tokyo, `latency_watch.py`): after ≥ 48 h, NEW BOX if > 10% of samples have pm p90 > 200 ms or > 0.5% of rows are > 1 s late. Tokyo's pre-split CSV was moved to `~/shadow-latency-pre-split.csv`.

## Services
**Tokyo** (`deploy/shadow_services.sh`, `~/lighter-flips`, system python3):
- `updown-rec`, `shadow-latency` (15 min), `momentum-eval` (00:25 UTC), `ohioai-match` (00:45 UTC).
- `n8n`, `n8n-job-runner`, `onetouch-shadow` were stopped and disabled on 2026-11-14.

**Dublin** (`deploy/dublin_setup.sh`, `~/lighter-flips`, venv `~/shadow-venv`): the same four units, chrony on Amazon Time Sync (offset < 1 µs).

| Output | Path (both boxes) |
|---|---|
| Recordings | `~/shadow-rec/YYYY-MM-DD/{pm,bn,tr}-HH.bin` (14-day retention) |
| Latency | `~/shadow-latency.csv` |
| Momentum | `~/mom-res/report.txt` |
| OhioAI match | `~/ohioai/match-<day>.txt` |

## Next
- After about 3 days: a Tokyo vs Dublin comparison on the same markets (book freshness, momentum fills by box, OhioAI lead/lag by box).
- Then decide where the lead-lag bot and live Octopus run. Octopus: first a read-only `tentacle_ws` in Dublin to compare signal arrival.

## Code
Branch `research/shadow-trades` (from `research/lighter-flips`):
- `7ffb3cd`: trade capture, momentum rule, OhioAI matcher;
- `641e3b2`: latency monitor, Tokyo deploy;
- `a2a5b2a`: one socket per token, `latency_watch detail`;
- `fe011e2`: Dublin setup.
