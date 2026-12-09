# Favourite-flip maker on Lighter BTC/ETH 15m: test design and interim read

**Status (2026-11-12 19:49 UTC): interim read on 1.39 days (about 132 windows per asset). All 16 pre-registered rows have a negative 5 s markout (−2.1 to −12.6¢ per share), so none can pass. The formal verdict stays at ≥ 5 days (about 16 Nov), but a reversal is very unlikely. The mechanism matches the Polymarket study: adverse selection, which a faster refresh off Polymarket's price doesn't fix.**

## Idea
Run the favourite-flip bet from the Polymarket study on Lighter, where:
- maker competition looks thin (mostly market makers);
- the maker fee is 0;
- orders never need modifying, which matters because cancel/modify is slow on standard accounts (300 ms).

## Known risk, from the Polymarket 5m study
- **That study failed for two reasons:** the price was already calibrated, and resting bids were adversely selected. The favourite's win rate fell from 88–97% when unfilled to 65–67% when filled.
- **Thin competition doesn't remove adverse selection:** with few makers, an informed taker's sell lands on our bid. The sampled Lighter takers look professional (account 90843: 100k-volume fee tier).
- **A never-cancelled bid is the most exposed kind of order.** The 140–300 ms taker delay protects only makers who pull their quotes.
- **What could still work:** Lighter spreads are often about 4–5¢. A bid placed below Polymarket's fair earns that discount on each fill, which might outweigh the adverse selection. The markout columns measure this trade-off.
- **Correction:** the earlier flip study was Polymarket **BTC 5m**, not 15m.

## Interim read, 2026-11-11 10:30 UTC to 2026-11-12 19:49 UTC (1.39 days, 264 windows)

**Pre-registered rows (X = 0.70, first flip, both sides; per filled share; $/day at 10-share orders)**

| Asset | Side | Rule | Shares | To settlement | vs fair at fill | vs fair 5 s later | $/day (90% range) |
|---|---|---|---|---|---|---|---|
| BTC | dog | fair3, 60 s | 220 | −8.5¢ | −4.4¢ | −5.8¢ | −13 (−34, +7) |
| BTC | dog | fair3, to close | 925 | −7.3¢ | −7.4¢ | −7.9¢ | −49 (−90, −7) |
| BTC | dog | rf5, to close | 594 | −4.2¢ | −0.3¢ | −4.4¢ | −18 (−57, +21) |
| BTC | fav | fair3, 60 s | 206 | −16.6¢ | −0.6¢ | −2.1¢ | −25 (−57, +1) |
| BTC | fav | fair3, to close | 860 | −16.5¢ | −11.8¢ | −11.9¢ | −103 (−147, −47) |
| BTC | fav | rf5, to close | 693 | −7.6¢ | +0.2¢ | −3.7¢ | −38 (−79, +5) |
| ETH | dog | fair3, to close | 692 | −10.4¢ | −7.3¢ | −6.8¢ | −52 (−82, −13) |
| ETH | dog | rf5, to close | 400 | −12.6¢ | −5.4¢ | −5.7¢ | −36 (−65, −6) |
| ETH | fav | fair3, to close | 880 | −9.7¢ | −12.8¢ | −12.6¢ | −62 (−119, −6) |
| ETH | fav | rf5, to close | 513 | −14.2¢ | −3.8¢ | −8.3¢ | −52 (−92, −11) |

- The `fair5` 20 s rows filled only 20–60 shares per side (too few to read), all with a negative 5 s markout. ETH `fair3` 60 s filled 112–175 shares, both negative.
- **Posted once, to the close:** the worst rows, −7 to −13¢ against fair at the fill. A losing token trades through a fixed bid.

**Re-post speed (X 0.70, first flip, to the close; 28 rows)**
- A faster refresh lifts the markout *at the fill* by about 1–3¢. For example, BTC fav rf3: −0.2¢ → rf3s3: +1.7¢. ETH fav rf3: −3.5¢ → rf3s3: +0.4¢.
- **The 5 s markout is negative in all 28 rows (−2.6 to −8.6¢).** Takers sell into the bid ahead of a move that Polymarket's price shows only seconds later. Re-pricing off that price can't avoid it; it would take a leading signal (BTC spot or Chainlink) plus cancels faster than the 300 ms standard-account hold.
- **Order load:** 30–50 posts per flip at 10 s, 80–100 at 5 s, 115–180 at 3 s.

**Cells with ≥ 200 filled shares and a 90% range above 0: 7 of 5,040.**
- They cluster on X = 0.60 BTC (rf3s3 / rf3s5) plus 2 ETH cells.
- All 7 have a **negative 5 s markout** (−0.9 to −3.5¢). Their gains are settlement luck at about 2 standard errors, among 5,040 cells. Not a signal.

## Method (`lighter_flips.py`, branch `research/lighter-flips`, based on `research/lighter-shadow`)
- **Flip clock:** Polymarket 15m mid of the same window; `--clock lighter` uses Lighter's own mid. X ∈ {0.60, 0.65, 0.70, 0.75, 0.80}; k = 1, 2, 3+.
- **Orders:** 250 ms after the flip, good-till-time post-only buys of the new favourite or the underdog (buying Down means selling Up at 1 − q). 10 shares, never modified or cancelled.
  - `join`: Lighter's best bid of that side, posted once.
  - `fairH`: Polymarket fair of that side − H¢ (2, 3, 5, 7, 10, 15), posted once.
  - `rfH[sS]`: an S-second order (10 s default; also 3 and 5) at the *current* fair − H¢, re-posted as a new order each time it expires.
  - Skipped if it would cross Lighter's ask. Lifetimes: 10, 20, 30, 60, 300 s, or to the close.
- **Fill:** only by recorded Lighter taker trades. If our price improved the best bid, any taker sell at ≤ our price fills us; if we joined a level, only a trade strictly through our price counts.
- **Result:** to settlement (Lighter outcome, else Polymarket winner; fee 0, no rebates), plus markout vs Polymarket fair at the fill and 5 s later.
- **Tests:** 6 synthetic cases, all passing.

## Pre-registered decision rules (fixed before data)
- **Primary:** X = 0.70, k = 1, both sides, `fair3`, lifetimes 60 s and to the close.
- **Secondary (added 11 Nov 10:50 UTC, chosen on mechanism):** `rf5` to the close, and `fair5` with a 20 s lifetime.
- **Pass after ≥ 5 days, all of:** to settlement > 0 with the 90% range above 0; 5 s markout > 0; ≥ 500 filled shares.
- 3 s / 5 s re-post variants and all other cells are descriptive only.
- **Capacity:** under about $10/day isn't worth running.
- **Before any live re-posting:** confirm Lighter's order-submission limit for a standard account.

## Run on EC2
```
cd ~/lighter-flips && python3 lighter_flips.py report --lt ~/lighter-data --pm ~/shadow-rec
```
Updating: `git -C ~/lighter-shadow fetch origin research/lighter-flips:refs/remotes/origin/research/lighter-flips && git -C ~/lighter-flips checkout --detach origin/research/lighter-flips`. Full table: `--all` or `~/lighter-data/lighter_flips_summary.csv`.

## Limits
- Fills come only from existing flow; queue position inside a level is approximated.
- Re-posting assumes a new order rests immediately and that no rate limit binds.
- Trade times are on the exchange clock and Polymarket on the recorder clock (Tokyo); Polymarket's book arrives about 120 ms late there, which slightly flatters the markout at the fill but not at 5 s.
- Only BTC/ETH 15m; Lighter has no 5m series.
