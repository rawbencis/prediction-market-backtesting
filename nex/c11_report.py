"""C11 (frozen/C11_plan.json): one forward read of the near-misses on hours no C-test had read.
H1, H2 from cache/decay11 (signals with T >= 2026-12-15 03:00 UTC); H3 from cache/c11c (C3c replay, xrp 5m, 12-15).
Usage: cd nex && python c11_report.py
"""

import glob

import numpy as np
import pandas as pd

from c1_report import boot, net

T0 = 1797303600000  # 2026-12-15 03:00 UTC


def chase(h, L):
    am = pd.to_numeric(h.am150, errors="coerce")
    f = h[(am > 0) & (am <= h.ask + 100 * L) & (am <= 9500) & (h.as150 >= 5)].assign(px=am)
    v = np.concatenate([net(x.px, x.win, a).values for a, x in f.groupby("asset")]) if len(f) else np.zeros(0)
    e = np.concatenate([x.e.values for a, x in f.groupby("asset")]) if len(f) else np.zeros(0)
    lo, hi = boot(v, e) if len(f) >= 20 else (np.nan, np.nan)
    return len(h), len(f), (v.mean() if len(f) else np.nan), lo, hi


def main():
    d = pd.concat([pd.read_csv(f) for f in sorted(glob.glob("../cache/decay11/sig-*.csv"))], ignore_index=True)
    d = d[(d["T"] >= T0) & (d.stale == 0) & (d.left >= 30)].sort_values("T")
    d["k"] = d.groupby(["asset", "tf", "bp", "e"]).cumcount()
    d = d[(d.k < 2) & d.win.notna()]
    hrs = (d["T"].max() - T0) / 3.6e6 if len(d) else 0
    print(f"H1/H2 data: {len(d)} capped signals, {hrs:.1f} hours from 2026-12-15 03:00 UTC")
    for nm, h in (("H1 btc 5m, BP 4, L 10", d[(d.asset == "btc") & (d.tf == 5) & (d.bp == 4)]), ("H2 all groups pooled, BP 8, L 10", d[d.bp == 8])):
        n, nf, m, lo, hi = chase(h, 10)
        ok = nf >= 100 and m >= 1.0 and lo > 0
        print(f"{nm}: signals {n}, fills {nf}, net {m:+.2f} c/share [{lo:+.2f}, {hi:+.2f}] (windows resampled) -> {'PASS' if ok else 'does not pass'}")
    print("H3: python nex/c3b_maker.py --report cache/c11c  (row xrp | 5 | no pull | 10)")

if __name__ == "__main__":
    main()
