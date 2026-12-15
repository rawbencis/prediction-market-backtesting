"""Tables for nex/prints.py output (B3, A6, C3). Usage: python nex/prints_report.py cache/prints [b3|age|c3]"""

import glob
import sys

import numpy as np
import pandas as pd

RNG = np.random.default_rng(20261215)


def load(dirn, k):
    d = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{dirn}/{k}-*.csv"))], ignore_index=True)
    d = d[d.reg != "pause"].copy()
    d["regime"] = np.where(d.reg == "legacy", "legacy", "nex")
    return d


def boot_ratio(num, den, cl, n=2000):
    s = pd.DataFrame({"a": num, "b": den, "c": cl}).groupby("c")[["a", "b"]].sum()
    if len(s) < 5 or s.b.sum() <= 0:
        return np.nan, np.nan
    idx = RNG.integers(0, len(s), (n, len(s)))
    m = s.a.values[idx].sum(1) / np.maximum(s.b.values[idx].sum(1), 1e-9)
    return 100 * np.percentile(m, 5), 100 * np.percentile(m, 95)


def b3(dirn):
    d = load(dirn, "pr")
    d["cl"] = d.asset + d.tf.astype(str) + "_" + d.e.astype(str)
    w = d[d.haswin == 1]
    w = w.assign(tk=w.sh_win - w.sh_px - w.sh_fee, mk=w.sh_px - w.sh_win)
    print("B3a. All taker prints, settled, c/share (share-weighted; CI = 90% window bootstrap). Maker = resting side, no rebate.")
    print("| regime | asset | tf | days | prints | shares | taker net | maker at settlement [90% CI] | maker markout 100 ms | 1 s | 5 s |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for (rg, a, tf), g in w.groupby(["regime", "asset", "tf"]):
        lo, hi = boot_ratio(g.mk.values, g.sh.values, g.cl.values)
        print(f"| {rg} | {a} | {tf} | {g.day.nunique()} | {int(g.prints.sum()):,} | {g.sh.sum():,.0f} | {100 * g.tk.sum() / g.sh.sum():+.2f} | {100 * g.mk.sum() / g.sh.sum():+.2f} [{lo:+.2f}, {hi:+.2f}] |"
              f" {100 * g.sh_mo100.sum() / g.shv100.sum():+.2f} | {100 * g.sh_mo1000.sum() / g.shv1000.sum():+.2f} | {100 * g.sh_mo5000.sum() / g.shv5000.sum():+.2f} |")  # fmt: skip
    print("\nB3b. Calibration: taker win rate minus price paid (points, before fee), all assets pooled by fee class, price bucket x time left")
    w = w.assign(cls=np.where(w.asset == "btc", "btc", "alts"))
    for (rg, cls), g in w.groupby(["regime", "cls"]):
        t = g.groupby(["pb", "lb"])[["sh_win", "sh_px", "sh"]].sum()
        t["edge"] = 100 * (t.sh_win - t.sh_px) / t.sh
        print(f"\n{rg} {cls}: rows = taker price bucket (c), columns = seconds left (bucket start); shares in thousands in brackets")
        e, s = t.edge.unstack("lb"), (t.sh / 1000).unstack("lb")
        print("| price | " + " | ".join(str(c) for c in e.columns) + " |")
        print("|---|" + "---|" * len(e.columns))
        for pb in e.index:
            print(f"| {pb}-{pb + 10} | " + " | ".join(f"{e.loc[pb, c]:+.1f} ({s.loc[pb, c]:.0f}k)" if not np.isnan(e.loc[pb, c]) else "" for c in e.columns) + " |")
    print("\nB3c. Resting-side markout at 1 s by price bucket (10-90c only), c/share")
    m = d[(d.pb >= 10) & (d.pb < 90)]
    for (rg, a, tf), g in m.groupby(["regime", "asset", "tf"]):
        t = g.groupby("lb")[["sh_mo1000", "shv1000", "sh_mo5000", "shv5000"]].sum()
        print(rg, a, tf, " | ".join(f"left>={lb}: 1s {100 * r.sh_mo1000 / max(r.shv1000, 1e-9):+.2f} 5s {100 * r.sh_mo5000 / max(r.shv5000, 1e-9):+.2f} ({r.shv1000 / 1000:.0f}k)" for lb, r in t.iterrows()))


def age(dirn):
    d = load(dirn, "age")
    print("A6. Age of the touch a print hit (exchange ms since the touch on that side became at least as good as the print price)")
    t = d[d.gone == 0].groupby(["regime", "asset", "tf", "ab"]).n.sum().unstack("ab", fill_value=0)
    t = t.div(t.sum(1), axis=0)
    print("| regime | asset | tf | prints | " + " | ".join(f">={c} ms" for c in t.columns) + " | hit a price not on offer just before |")
    print("|---|---|---|---|" + "---|" * (len(t.columns) + 1))
    tot = d.groupby(["regime", "asset", "tf"]).n.sum()
    gone = d[d.gone == 1].groupby(["regime", "asset", "tf"]).n.sum()
    for k, r in t.iterrows():
        print(f"| {k[0]} | {k[1]} | {k[2]} | {int(tot[k]):,} | " + " | ".join(f"{v:.1%}" for v in r.values) + f" | {gone.get(k, 0) / tot[k]:.2%} |")
    g = d[d.gone == 1].groupby(["regime", "ab"]).n.sum().unstack("ab", fill_value=0)
    print("\nprints at a price not on offer just before, by ms since that price was last on offer:")
    print(g.to_string())


def c3(dirn):
    d = load(dirn, "c3")
    d["cl"] = d.asset + d.tf.astype(str) + "_" + d.e.astype(str)
    w = d[d.haswin == 1]
    print("C3 proxy: resting side of every touch print (10-90c, >= 30 s left), fills avoided for 2 s after a Binance move received C ms before")
    print("| regime | asset | tf | BP | C ms | fills | shares | 1 s markout | 5 s | settlement [90% CI] |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    ok = []
    for (rg, a, tf, bp, c), g in w.groupby(["regime", "asset", "tf", "bp", "C"]):
        lo, hi = boot_ratio(g["set"].values, g.sh.values, g.cl.values)
        m1, st = 100 * g.s1.sum() / g.sv.sum(), 100 * g["set"].sum() / g.sh.sum()
        print(f"| {rg} | {a} | {tf} | {bp or '-'} | {c if c >= 0 else 'no pull'} | {int(g.n.sum()):,} | {g.sh.sum():,.0f} | {m1:+.2f} | {100 * g.s5.sum() / g.sv.sum():+.2f} | {st:+.2f} [{lo:+.2f}, {hi:+.2f}] |")
        if rg == "nex" and st >= 0.5 and m1 > 0 and lo > 0 and g.n.sum() >= 100:
            ok.append((a, tf, bp, c, round(st, 2), round(lo, 2)))
    n = len(w[w.regime == "nex"].groupby(["asset", "tf", "bp", "C"]))
    print(f"\nNEX cells looked at: {n}; clearing the bar (settlement >= +0.5c, 1 s markout > 0, CI low > 0, >= 100 fills): {len(ok)} {ok}; expected by chance at 5%: {0.05 * n:.1f}")


if __name__ == "__main__":
    for k in sys.argv[2:] or ["b3", "age", "c3"]:
        {"b3": b3, "age": age, "c3": c3}[k](sys.argv[1])
        print()
