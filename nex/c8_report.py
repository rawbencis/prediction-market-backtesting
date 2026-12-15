"""C8 read (frozen/C8_plan.json): the C1 signal with a wide limit, paying the exchange's ask at our match time.
Usage: cd nex && python c8_report.py ../cache/decay8 [--regime nex|legacy]
"""

import glob
import sys

import numpy as np
import pandas as pd

from c1_report import boot, net

LS = (3, 6, 10)


def main():
    want = sys.argv[sys.argv.index("--regime") + 1] if "--regime" in sys.argv else "nex"
    d = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{sys.argv[1]}/sig-*.csv"))], ignore_index=True)
    d = d[(d.reg != "pause") & (d.stale == 0) & (d.left >= 30)].copy()
    d["regime"] = np.where(d.reg == "legacy", "legacy", "nex")
    d = d[d.regime == want].sort_values("T")
    d["k"] = d.groupby(["asset", "tf", "bp", "e"]).cumcount()
    d = d[(d.k < 2) & d.win.notna()]
    d["grp"] = np.where(d.asset.isin(["btc", "eth"]), d.asset, "sol/xrp/doge") + " " + d.tf.astype(str) + "m"
    d["cl"] = d.tf.astype(str) + "_" + d.e.astype(str)  # whole windows: the assets of a pooled group fill on the same move
    print(f"regime {want}: days {sorted(d.day.unique())}; signals {len(d)}")
    print("| group | BP | L c | signals | fills @150 | fill share | paid - seen c | NET c/share [90% CI] | fills @100 | net @100 | mid 1 s after the match - price paid (c) |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    n = 0
    ok = []
    for (g, bp), h in d.groupby(["grp", "bp"]):
        for L in LS:
            res = {}
            for hold in (150, 100):
                am, sz = pd.to_numeric(h[f"am{hold}"], errors="coerce"), h[f"as{hold}"]
                f = h[(am > 0) & (am <= h.ask + 100 * L) & (am <= 9500) & (sz >= 5)].assign(px=am)
                v = np.concatenate([net(x.px, x.win, a).values for a, x in f.groupby("asset")]) if len(f) else np.zeros(0)
                cl = np.concatenate([x.cl.values for a, x in f.groupby("asset")]) if len(f) else np.zeros(0)
                res[hold] = (f, v, cl)
            f, v, cl = res[150]
            lo, hi = boot(v, cl) if len(f) >= 20 else (np.nan, np.nan)
            n += 1
            if len(f) >= 100 and v.mean() >= 1 and lo > 0:
                ok.append((g, bp, L, len(f), round(v.mean(), 2), round(lo, 2)))
            v1 = res[100][1]
            print(f"| {g} | {bp} | {L} | {len(h)} | {len(f)} | {len(f) / max(len(h), 1):.0%} | {((f.px - f.ask) / 100).mean() if len(f) else float('nan'):+.2f} |"
                  f" {v.mean() if len(f) else float('nan'):+.2f} [{lo:+.2f}, {hi:+.2f}] | {len(res[100][0])} | {v1.mean() if len(v1) else float('nan'):+.2f} | |")  # fmt: skip
    print(f"\ncells looked at: {n}; clearing the bar: {len(ok)} {ok}; expected by chance: {0.05 * n:.1f}")


if __name__ == "__main__":
    main()
