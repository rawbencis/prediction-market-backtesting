"""HP1 dev / holdout analysis over lf1/out/hp1_<mode>/DAY.parquet (frozen/HP1_plan.json).

python3 lf1/hp1_analyze.py dev  --days D1 .. D8   -> lf1/out/hp1_dev/cells.csv, frozen/HP1_pick.json or HP1_closed.json
python3 lf1/hp1_analyze.py hold --days D1 .. D8   -> lf1/out/hp1_hold/verdict.json
Cell = trigger (hard X0/X1/X2, soft X3/X5/X8) x scope (pooled/btc/eth) at D = 160, pessimistic fill.
net c per pair-share = 100 * sum(pnl incl. lone legs) / sum(Q) over attempts with >= 1 leg filled; pairs = attempts with
both legs filled; 90% CI: bootstrap B = 2000 (seed 20261201) resampling hours (BTC and ETH of one hour together).
"""
import argparse, json, subprocess, sys
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, OUT, boot_ratio  # noqa: E402
from pair import CELLS  # noqa: E402

BAR, MIN_PAIRS_DEV, MIN_PAIRS_HOLD, MIN_USD_DAY = 1.5, 20, 30, 2.0


def stats(g, ndays, k="D160_pess"):
    f = g[(g[f"{k}_qlo"] > 0) | (g[f"{k}_qhi"] > 0)]
    sh = f.Q.sum()
    lo, hi, _ = boot_ratio(f[f"{k}_pnl"], f.Q, f["T"]) if len(f) else (np.nan,) * 3
    dd = f.groupby("day")[f"{k}_pnl"].sum()
    fp = g[(g["D160_plain_qlo"] > 0) | (g["D160_plain_qhi"] > 0)]
    f3 = g[(g["D300_pess_qlo"] > 0) | (g["D300_pess_qhi"] > 0)]
    return dict(attempts=len(g), filled=len(f), pairs=int(f[f"{k}_pair"].sum()), lone=int(f[f"{k}_lone"].sum()),
                net=f[f"{k}_pnl"].sum() / sh * 100 if sh else np.nan, lo=lo, hi=hi,
                usd_day=f[f"{k}_pnl"].sum() / ndays, days_pos=int((dd > 0).sum()), days_fill=len(dd),
                net_plain=fp["D160_plain_pnl"].sum() / fp.Q.sum() * 100 if len(fp) else np.nan,
                net_D300=f3["D300_pess_pnl"].sum() / f3.Q.sum() * 100 if len(f3) else np.nan,
                mean_cost=g.cost.mean() if len(g) else np.nan, between_share=g.between.mean() if len(g) else np.nan,
                pays_ge_1=float((g.payoff >= 1).mean()) if len(g) else np.nan)


def grid(df, ndays):
    rows = []
    for c in CELLS:
        for sc in ("pooled", "btc", "eth"):
            g = df[df.cell == c] if len(df) else df
            if sc != "pooled" and len(g):
                g = g[g.asset == (0 if sc == "btc" else 1)]
            rows.append(dict(cell=c, scope=sc, **stats(g, ndays)))
    return pd.DataFrame(rows)


def load(mode, days):
    d = OUT / f"hp1_{mode}"
    df = pd.concat([pd.read_parquet(d / f"{x}.parquet") for x in days], ignore_index=True)
    hv = pd.concat([pd.read_parquet(d / f"{x}_hedge.parquet") for x in days], ignore_index=True)
    return df, hv


def hedge_summary(hv):
    if not len(hv):
        return {}
    e = hv[hv.pair_exists == True]  # noqa: E712
    return dict(positions=len(hv), pair_exists=len(e), with_1h_ask=int(e.cost.notna().sum()) if "cost" in e else 0,
                cost=e.cost.describe().round(4).to_dict() if "cost" in e and e.cost.notna().any() else None,
                ask1h_sz_median=float(e.ask1h_sz.median()) if "ask1h_sz" in e and e.ask1h_sz.notna().any() else None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["dev", "hold"])
    ap.add_argument("--days", nargs="+", required=True)
    ap.add_argument("--frozen", type=Path, default=ROOT / "frozen", help="test only")
    ap.add_argument("--out", type=Path, help="test only")
    A = ap.parse_args()
    global OUT
    if A.out:
        OUT = A.out
    assert len(A.days) == 8, "8 full days"
    df, hv = load(A.mode, A.days)
    o = grid(df, 8)
    od = OUT / f"hp1_{A.mode}"
    o.to_csv(od / "cells.csv", index=False)
    hs = hedge_summary(hv)
    pd.set_option("display.width", 220)
    print(o.round(3).to_string(index=False))
    print("hedge view:", json.dumps(hs, default=float))
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if A.mode == "dev":
        el = o[o.pairs >= MIN_PAIRS_DEV]
        if not (el.net >= BAR).any():
            json.dump(dict(test="HP1", verdict="CLOSED: no dev cell with >= 20 pairs nets >= +1.5 c per pair-share", days=A.days,
                           code_commit=commit, cells=o.to_dict("records"), hedge_view=hs),
                      open(A.frozen / "HP1_closed.json", "w"), indent=1, default=float)
            print("VERDICT: CLOSED")
        else:
            p = el.sort_values(["lo", "pairs"], ascending=[False, False]).iloc[0].to_dict()
            json.dump(dict(test="HP1", pick=dict(cell=p["cell"], scope=p["scope"], entry="D = 160, pessimistic fill, size = smaller displayed size capped at 30"),
                           dev=p, dev_days=A.days, code_commit=commit, hedge_view=hs,
                           PASS="holdout net >= +1.5 c per pair-share incl. lone legs, lower bound > 0, >= 30 pairs, >= $2/day at displayed size"),
                      open(A.frozen / "HP1_pick.json", "w"), indent=1, default=float)
            print("VERDICT: PICK", p["cell"], p["scope"])
    else:
        pk = json.load(open(A.frozen / "HP1_pick.json"))["pick"]
        r = o[(o.cell == pk["cell"]) & (o.scope == pk["scope"])].iloc[0].to_dict()
        ok = r["net"] >= BAR and r["lo"] > 0 and r["pairs"] >= MIN_PAIRS_HOLD and r["usd_day"] >= MIN_USD_DAY
        r["verdict"] = "PASS" if ok else "FAIL"
        json.dump(dict(pick=pk, days=A.days, **r), open(od / "verdict.json", "w"), indent=1, default=float)
        print("VERDICT:", r["verdict"], json.dumps(r, default=float))


if __name__ == "__main__":
    main()
