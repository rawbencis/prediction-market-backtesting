"""LF1 analysis over built records (frozen/LF1_plan.json).

python3 lf1/analyze.py dev                          -> lf1/out/dev/cells.csv, summary.json; stop rule / pick -> frozen/LF1_pick.json|LF1_closed.json
python3 lf1/analyze.py second                       -> 11-21..11-27 labelled second look (after the pick/closed file)
python3 lf1/analyze.py hold --days D1 .. D14 --pf1-read-confirmed   -> holdout verdict for the frozen pick
"""
import argparse, json, subprocess, sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import norm
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, OUT, days, hour, boot_ratio  # noqa: E402
from lf1_sim import SPECS  # noqa: E402

BUCKETS = {"[120,60)": (60, 120), "[60,30)": (30, 60), "[30,10)": (10, 30), "[10,0)": (0, 10), "all": (0, 120)}
SCOPES = ("pooled", "btc", "eth")
PK = "D160_q5"
BAR, MINF = 1.5, 100


def top3(ds):
    parts = []
    for d in ds:
        for h in range(24):
            T = hour(d, h, "lt")
            T = T[T["tf"] == 15]
            parts.append(pd.DataFrame(dict(id=T["id"], s=T["s"].astype(float), acc=np.where(T["buy"] == 1, T["ba"], T["aa"]))))
    t = pd.concat(parts).drop_duplicates("id")
    return set(int(x) for x in t.groupby("acc").s.sum().nlargest(3).index)


def fills(g, k, mode):
    m = g[f"{k}_qty"] > 0
    if mode == "pess":
        m &= g[f"{k}_pess"] == 1
    return g[m]


def cell_stats(g, ndays, top, k=PK):
    r = dict(triggers=len(g), trig_day=len(g) / ndays)
    fp, fa = fills(g, k, "pess"), fills(g, k, "plain")
    r["fill_plain"] = len(fa) / max(len(g), 1)
    r["fill_pess"] = len(fp) / max(len(g), 1)
    r["fills"] = len(fp)
    sh = fp[f"{k}_qty"].sum()
    r["net"] = fp[f"{k}_pnl"].sum() / sh * 100 if sh else np.nan
    r["lo"], r["hi"], r["se"] = boot_ratio(fp[f"{k}_pnl"], fp[f"{k}_qty"], fp.epoch) if len(fp) else (np.nan,) * 3
    sha = fa[f"{k}_qty"].sum()
    r["net_plain"] = fa[f"{k}_pnl"].sum() / sha * 100 if sha else np.nan
    for kk, nm in (("D300_q5", "net_D300"), ("D160_q30", "net_q30")):
        f2 = fills(g, kk, "pess")
        s2 = f2[f"{kk}_qty"].sum()
        r[nm] = f2[f"{kk}_pnl"].sum() / s2 * 100 if s2 else np.nan
    f30 = fills(g, "D160_q30", "pess")
    r["usd_day_q5"] = fp[f"{k}_pnl"].sum() / ndays
    r["usd_day_q30"] = f30["D160_q30_pnl"].sum() / ndays
    dd = fp.groupby("day")[f"{k}_pnl"].sum()
    r["days_pos"] = int((dd > 0).sum())
    r["days_fill"] = len(dd)
    r["mean_px_c"] = (fp[f"{k}_px"] * fp[f"{k}_qty"]).sum() / sh * 100 if sh else np.nan
    r["win"] = (fp.win * fp[f"{k}_qty"]).sum() / sh if sh else np.nan
    r["taker_hit_first"] = g[f"{k}_hit"].mean() if len(g) else np.nan
    accs = [int(a) for s in g.loc[g[f"{k}_hit"] == 1, f"{k}_hitacc"] for a in s.split(",") if a]
    r["hit_top3_share"] = np.mean([a in top for a in accs]) if accs else np.nan
    # null: priced at the mid at the match row
    if sh:
        mm = fp[f"{k}_midm"]
        null = -((fp[f"{k}_px"] - mm) * fp[f"{k}_qty"]).sum() / sh * 100 - fp[f"{k}_fee"].sum() / sh * 100
        r["null"] = null
        r["p_clear_null"] = float(1 - norm.cdf((BAR - null) / r["se"])) if r["se"] and r["se"] > 0 else np.nan
    else:
        r["null"] = r["p_clear_null"] = np.nan
    return r


def grid(df, ndays, top):
    rows = []
    for spec in SPECS:
        g0 = df[df.spec == spec]
        for b, (lo, hi) in BUCKETS.items():
            g1 = g0[(g0.sec_left > lo) & (g0.sec_left <= hi)] if b != "all" else g0
            for sc in SCOPES:
                g = g1 if sc == "pooled" else g1[g1.asset == sc]
                rows.append(dict(spec=spec, bucket=b, scope=sc, **cell_stats(g, ndays, top)))
    return pd.DataFrame(rows)


def load(dir_, ds):
    return pd.concat([pd.read_parquet(OUT / dir_ / f"{d}.parquet") for d in ds], ignore_index=True)


def commit():
    return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def dev():
    ds = days("2026-11-11", "2026-11-20")
    df = load("records", ds)
    top = top3(ds)
    o = grid(df, len(ds), top)
    od = OUT / "dev"
    od.mkdir(parents=True, exist_ok=True)
    o.to_csv(od / "cells.csv", index=False)
    el = o[o.fills >= MINF]
    clear = el[el.net >= BAR]
    summ = dict(cells=len(o), cells_nonempty=int((o.triggers > 0).sum()), eligible=len(el), clear_bar=len(clear),
                expected_by_chance=float(el.p_clear_null.sum()), lb_pos=int((el.lo > 0).sum()),
                top3=sorted(top), records=len(df), windows=int(df[["asset", "epoch"]].drop_duplicates().shape[0]))
    pd.set_option("display.width", 250)
    cols = ["spec", "bucket", "scope", "triggers", "trig_day", "fill_plain", "fill_pess", "fills", "net", "lo", "hi", "net_plain",
            "net_D300", "net_q30", "usd_day_q5", "usd_day_q30", "days_pos", "days_fill", "taker_hit_first", "hit_top3_share", "null"]
    top10 = el.sort_values(["lo", "fills"], ascending=[False, False]).head(10)
    print(json.dumps(summ, indent=1))
    print("TOP 10 by lower bound (eligible):")
    print(top10[cols].round(3).to_string(index=False))
    print("ALL-bucket pooled cells:")
    print(o[(o.bucket == "all") & (o.scope == "pooled")][cols].round(3).to_string(index=False))
    if len(clear) == 0:
        summ["verdict"] = "CLOSED: no cell with >= 100 pessimistic dev fills nets >= +1.5 c/share at D = 160"
        best = top10.iloc[0].to_dict() if len(top10) else None
        json.dump(dict(test="LF1", verdict=summ["verdict"], code_commit=commit(), dev=summ,
                       best_lower_bound_cell={k: (v if not isinstance(v, (np.floating, np.integer)) else float(v)) for k, v in (best or {}).items()}),
                  open(ROOT / "frozen" / "LF1_closed.json", "w"), indent=1, default=float)
    else:
        p = el.sort_values(["lo", "fills"], ascending=[False, False]).iloc[0].to_dict()
        summ["verdict"] = "PICK"
        json.dump(dict(test="LF1", pick=dict(spec=p["spec"], bucket=p["bucket"], scope=p["scope"], entry="D = 160, Q = 5, pessimistic fill, hold to settlement"),
                       dev={k: (float(v) if isinstance(v, (np.floating, np.integer, float, int)) else v) for k, v in p.items()},
                       grid=summ, code_commit=commit(),
                       holdout="the first 14 full recorded days from 2026-12-05 (lf1/fullday.py), opened once after PF1's holdout is read",
                       PASS="net >= +1.5 c/share (pessimistic, D = 160), lower bound > 0, >= 100 fills, positive on >= 9 of 14 days"),
                  open(ROOT / "frozen" / "LF1_pick.json", "w"), indent=1, default=float)
    json.dump(summ, open(od / "summary.json", "w"), indent=1, default=float)
    print("VERDICT:", summ["verdict"])


def diag():
    """post-hoc diagnostic over out/diag_h120 (dev only, never picked, writes no frozen file)."""
    ds = days("2026-11-11", "2026-11-20")
    df = load("diag_h120", ds)
    o = grid(df, len(ds), top3(ds))
    (OUT / "diag").mkdir(parents=True, exist_ok=True)
    o.to_csv(OUT / "diag" / "cells_h120.csv", index=False)
    el = o[o.fills >= MINF]
    print(dict(cells=len(o), eligible=len(el), clear_bar=int((el.net >= BAR).sum()), expected=float(el.p_clear_null.sum()),
               lb_pos=int((el.lo > 0).sum())))
    fv = df[df.spec.str.startswith("FV")].copy()
    fv["p"] = np.where(fv.spec.str.endswith("W5"), fv.p5, fv.p30)
    fv["pb"] = pd.cut(fv.p, [.6, .7, .8, .9, .95, .99, 1.0001])
    print(fv.groupby("pb", observed=True).agg(n=("win", "size"), p=("p", "mean"), win=("win", "mean"), ask=("ask", "mean"),
                                               mid=("mid", "mean")).round(3).to_string())
    cols = ["spec", "bucket", "scope", "triggers", "fill_pess", "fills", "net", "lo", "hi", "net_plain", "net_D300", "usd_day_q5", "days_pos", "null"]
    print(el.sort_values("lo", ascending=False).head(10)[cols].round(2).to_string(index=False))
    print(o[(o.bucket == "all") & (o.scope == "pooled") & o.spec.str.startswith("FV")][cols].round(2).to_string(index=False))


def second():
    if not ((ROOT / "frozen" / "LF1_pick.json").exists() or (ROOT / "frozen" / "LF1_closed.json").exists()):
        raise SystemExit("second look only after the pick/closed file is committed")
    ds = days("2026-11-21", "2026-11-27")
    df = load("second_look", ds)
    top = top3(days("2026-11-11", "2026-11-20"))
    o = grid(df, len(ds), top)
    (OUT / "second").mkdir(parents=True, exist_ok=True)
    o.to_csv(OUT / "second" / "cells.csv", index=False)
    dv = pd.read_csv(OUT / "dev" / "cells.csv")
    m = dv.merge(o, on=["spec", "bucket", "scope"], suffixes=("_dev", "_2nd"))
    el = m[m.fills_dev >= MINF]
    print("second look (labelled; selects nothing): eligible dev cells", len(el), "; corr(dev net, 2nd net)",
          round(el[["net_dev", "net_2nd"]].corr().iloc[0, 1], 3))
    cols = ["spec", "bucket", "scope", "fills_dev", "net_dev", "lo_dev", "fills_2nd", "net_2nd", "lo_2nd", "hi_2nd", "days_pos_2nd"]
    print(el.sort_values("lo_dev", ascending=False).head(10)[cols].round(2).to_string(index=False))
    el.to_csv(OUT / "second" / "dev_vs_second.csv", index=False)


def hold(a):
    pf = ROOT / "frozen" / "LF1_pick.json"
    if not pf.exists() or not a.pf1_read_confirmed:
        raise SystemExit("needs frozen/LF1_pick.json and --pf1-read-confirmed")
    p = json.load(open(pf))["pick"]
    assert len(a.days) == 14 and min(a.days) >= "2026-12-05"
    df = load("holdout", a.days)
    top = top3(days("2026-11-11", "2026-11-20"))
    g = df[df.spec == p["spec"]]
    lo, hi = BUCKETS[p["bucket"]]
    if p["bucket"] != "all":
        g = g[(g.sec_left > lo) & (g.sec_left <= hi)]
    if p["scope"] != "pooled":
        g = g[g.asset == p["scope"]]
    r = cell_stats(g, 14, top)
    ok = r["net"] >= BAR and r["lo"] > 0 and r["fills"] >= MINF and r["days_pos"] >= 9
    r["verdict"] = "PASS" if ok else "FAIL"
    print(json.dumps(dict(pick=p, days=a.days, **r), indent=1, default=float))
    json.dump(dict(pick=p, days=a.days, **r), open(OUT / "holdout_verdict.json", "w"), indent=1, default=float)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["dev", "second", "hold", "diag"])
    ap.add_argument("--days", nargs="*")
    ap.add_argument("--pf1-read-confirmed", action="store_true")
    A = ap.parse_args()
    {"dev": dev, "second": second, "diag": diag, "hold": lambda: hold(A)}[A.mode]()
