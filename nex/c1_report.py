"""C1 / C4 read of nex/decay_all.py output (frozen/C1_plan.json, frozen/C4_plan.json).
Usage: python nex/c1_report.py cache/decay [--regime nex|legacy]
"""

import glob
import sys

import numpy as np
import pandas as pd

RATE = lambda a: 0.05 if a == "btc" else 0.01  # noqa: E731
RNG = np.random.default_rng(20261215)


def boot(v, cl, n=4000):
    """90% percentile interval of the mean of v, resampling clusters."""
    s = pd.DataFrame({"v": v, "c": cl}).groupby("c").v.agg(["sum", "size"])
    if len(s) < 5:
        return np.nan, np.nan
    idx = RNG.integers(0, len(s), (n, len(s)))
    m = s["sum"].values[idx].sum(1) / s["size"].values[idx].sum(1)
    return np.percentile(m, 5), np.percentile(m, 95)


def net(px, win, asset):
    p = px / 1e4
    return (win - p - RATE(asset) * p * (1 - p)) * 100


def main():
    dirn = sys.argv[1]
    want = sys.argv[sys.argv.index("--regime") + 1] if "--regime" in sys.argv else "nex"
    d = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{dirn}/sig-*.csv"))], ignore_index=True)
    d = d[(d.reg != "pause") & (d.stale == 0) & (d.left >= 30)].copy()
    d["regime"] = np.where(d.reg == "legacy", "legacy", "nex")
    d = d[d.regime == want].sort_values("T")
    d["k"] = d.groupby(["asset", "tf", "bp", "e"]).cumcount()
    d = d[d.k < 2]
    print(f"regime {want}: days {sorted(d.day.unique())}; signals after the 2-per-window cap {len(d)}; without a winner {d.win.isna().sum()}")
    d = d[d.win.notna()]
    d["cl"] = d.asset + d.tf.astype(str) + "_" + d.e.astype(str)
    print("| asset | tf | bp | signals | win | value at seen ask | fill share @150 | fills | paid - seen | NET filled @150 [90% CI] | unfilled at seen ask | fills @100 | net @100 |"
          " C4 fresh: signals | fill share | net [90% CI] |")
    print("|" + "---|" * 16)
    out = []
    for (a, tf, bp), h in d.groupby(["asset", "tf", "bp"]):
        v0 = net(h.ask, h.win, a)
        f = h[h.own150 == 1]
        u = h[h.own150 == 0]
        vf = net(f.px150, f.win, a)
        lo, hi = boot(vf.values, f.cl.values) if len(f) else (np.nan, np.nan)
        g = h[h.own100 == 1]
        vg = net(g.px100, g.win, a)
        hf = h[h.askF.between(1000, 9000)]
        ff = hf[hf.ownF150 == 1]
        vff = net(ff.pxF150, ff.win, a)
        lof, hif = boot(vff.values, ff.cl.values) if len(ff) else (np.nan, np.nan)
        se0 = v0.std() / max(len(h), 1) ** 0.5
        print(f"| {a} | {tf} | {bp} | {len(h)} | {h.win.mean():.1%} | {v0.mean():+.2f} ± {se0:.2f} | {len(f) / len(h):.0%} | {len(f)} |"
              f" {((f.px150 - f.ask) / 100).mean():+.2f} | **{vf.mean():+.2f}** [{lo:+.2f}, {hi:+.2f}] | {net(u.ask, u.win, a).mean():+.2f} | {len(g)} | {vg.mean():+.2f} |"
              f" {len(hf)} | {len(ff) / max(len(hf), 1):.0%} | {vff.mean():+.2f} [{lof:+.2f}, {hif:+.2f}] |")  # fmt: skip
        out.append((a, tf, bp, len(f), vf.mean(), lo))
    ok = [o for o in out if o[3] >= 100 and o[4] >= 1.0 and o[5] > 0]
    print(f"\ncells looked at: {len(out)}; cells clearing the bar (>= 100 fills, net >= +1.0c, CI low > 0): {len(ok)} {ok}")
    print(f"cells with CI low > 0 regardless of n: {sum(1 for o in out if o[5] > 0)}; expected by chance at 5%: {0.05 * len(out):.1f}")


if __name__ == "__main__":
    main()
