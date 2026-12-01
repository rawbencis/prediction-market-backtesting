"""HP1 step 2, descriptive (selects nothing): every 1h trade in the last 15 minutes of its hour, 2026-11-11..11-27,
against the recorded 15m book of the window [T+45, T+60) at the same instant.

1h trades: ~/trend-ladder/tl1/cache/hist/trades.jsonl (public API pull by TL1, read only). Strikes: lf1/cache/events_*.
For a 1h taker buy of side X at price q: the pays->=$1 partner exists only if (X = Up and the 1h strike is the lower one)
or (X = Down and the 1h strike is the higher one); the partner is the opposite side of the 15m market.
cost = q + fee(q) + 15m partner ask + fee(ask). Fair 1h price from the 15m mid +/- P(between) (Part A model, W = 30 min;
sigma from 1 s returns as frozen in LF1 and the horizon-matched sigma beside it).
python3 lf1/hp1_desc.py -> lf1/out/hp1/desc_trades.csv, desc.json
"""
import json, sys
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import OUT, days, d0, hour, guard, Book, Chainlink, p_between, fee  # noqa: E402

HIST = Path.home() / "trend-ladder" / "tl1" / "cache" / "hist" / "trades.jsonl"
CACHE = Path(__file__).resolve().parent / "cache"
A = {"btc": 0, "eth": 1}


def main():
    ev = {}
    for a in ("btc", "eth"):
        for tf in ("1h", "15m"):
            for l in (CACHE / f"events_{a}-updown-{tf}.jsonl").read_text().splitlines():
                x = json.loads(l)
                ev[(a, tf, x["start"])] = float(x["start_price"]) if x["start_price"] else None
    lo_s, hi_s = d0("2026-11-11"), d0("2026-11-28")
    tr = []
    for line in open(HIST):
        t = json.loads(line)
        if t["type"] != "trade" or not t["tag"].endswith("1h"):
            continue
        e = int(t["epoch"])
        ts = t["timestamp"] / 1000
        if not (lo_s <= e and e + 3600 <= hi_s and e + 2700 <= ts < e + 3600):
            continue
        tr.append(dict(asset=t["tag"].split("-")[0], H=e, ts=ts, p=float(t["price"]), s=float(t["size"]),
                       up_buy=bool(t["is_maker_ask"]), id=t["trade_id"]))
    df = pd.DataFrame(tr).drop_duplicates("id").sort_values("ts").reset_index(drop=True)
    rows = []
    for d in days("2026-11-11", "2026-11-27"):
        guard(d)
        z = d0(d)
        C = [hour(d, h, "lc") for h in range(24)]
        if d > "2026-11-11":
            C = [hour(days("2026-11-11", d)[-2], 23, "lc")] + C
        cl = Chainlink(np.concatenate(C))
        g = df[(df.H >= z) & (df.H < z + 86400)]
        for h in range(24):
            gh = g[g.H == z + h * 3600]
            if not len(gh):
                continue
            B = hour(d, h, "lb")
            B = B[B["tf"] == 15]
            for _, r in gh.iterrows():
                a, T = r.asset, int(r.H)
                K1, K2 = ev.get((a, "1h", T)), ev.get((a, "15m", T + 2700))
                o = dict(r)
                o.update(K1=K1, K2=K2, min_left=(T + 3600 - r.ts) / 60)
                side = "up" if r.up_buy else "down"
                q = r.p if r.up_buy else 1 - r.p
                o.update(side=side, q=q)
                if K1 is None or K2 is None:
                    rows.append(o)
                    continue
                one_lo = K1 <= K2
                partner = "down" if side == "up" else "up"
                o["pair_exists"] = (side == "up" and one_lo) or (side == "down" and not one_lo)
                bk = Book(B[(B["a"] == A[a]) & (B["e"] == T + 2700)])
                t_us = int(r.ts * 1e6)
                j = bk.row(t_us) if len(bk.l) else -1
                if j < 0 or bk.ask(partner, j) <= 0:
                    o["book"] = False
                    rows.append(o)
                    continue
                o["book"] = True
                o["two_sided"] = bool(bk.valid[j])
                pa = bk.ask(partner, j) / 1e4
                o["partner_ask"] = pa
                o["partner_ask_sz"] = float(bk.sides[partner][1][j, 0])
                o["cost"] = q + fee(q) + pa + fee(pa)
                o["under_1_c"] = (1 - o["cost"]) * 100
                if not bk.valid[j]:
                    rows.append(o)
                    continue
                up15 = bk.mid("up", j)
                lo_k, hi_k = min(K1, K2), max(K1, K2)
                for nm, sg in (("1s", cl.sigma(A[a], np.array([t_us]), 1800)[0][0]), ("h120", cl.sigma_h(A[a], t_us, 1800, 120))):
                    _, tsl, S = cl.sigma(A[a], np.array([t_us]), 1800)
                    pb = float(p_between(S, lo_k, hi_k, sg, (T + 3600) - tsl)[0])
                    # fair 1h price of the side bought, from the 15m mid
                    if one_lo:
                        fair = up15 + pb if side == "up" else (1 - up15) - pb
                    else:
                        fair = up15 - pb if side == "up" else (1 - up15) + pb
                    o[f"pb_{nm}"] = pb
                    o[f"fair_{nm}"] = fair
                    o[f"gap_{nm}_c"] = (q - fair) * 100
                rows.append(o)
            del B
        print(d, len(rows), flush=True)
    x = pd.DataFrame(rows)
    out = OUT / "hp1"
    out.mkdir(parents=True, exist_ok=True)
    x.to_csv(out / "desc_trades.csv", index=False)
    b = x[x.book == True]  # noqa: E712  (partner ask present)
    bt = b[b.two_sided == True]  # noqa: E712
    pe = b[b.pair_exists == True]  # noqa: E712
    cheap = pe[pe.cost < 1]
    summ = dict(trades_1h_last15=len(x), with_partner_ask=len(b), pair_exists=len(pe), pair_cost_under_1=len(cheap),
                shares_under_1=float(cheap.s.sum()), usd_1h_last15=float((x.q * x.s).sum()),
                cents_under_1=cheap.under_1_c.describe().round(2).to_dict() if len(cheap) else None,
                min_left_under_1=cheap.min_left.describe().round(2).to_dict() if len(cheap) else None,
                cost_all_pairs=pe.cost.describe().round(4).to_dict(),
                gap_1s_c=bt.gap_1s_c.describe().round(2).to_dict(), gap_h120_c=bt.gap_h120_c.describe().round(2).to_dict(),
                two_sided=len(bt), abs_gap_h120_median_c=float(bt.gap_h120_c.abs().median()), days=17)
    json.dump(summ, open(out / "desc.json", "w"), indent=1, default=float)
    print(json.dumps(summ, indent=1, default=float))
    pd.set_option("display.width", 220)
    cols = ["asset", "H", "min_left", "side", "q", "s", "K1", "K2", "partner_ask", "partner_ask_sz", "cost", "under_1_c", "gap_h120_c"]
    print(cheap.sort_values("under_1_c", ascending=False)[cols].head(30).round(4).to_string(index=False))


if __name__ == "__main__":
    main()
