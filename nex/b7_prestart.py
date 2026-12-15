"""B7: calibration of the 5m book before the window starts (descriptive). The UP mid at S seconds before start against the result.
Usage: python nex/b7_prestart.py DAY [DAY ...] -> cache/b7_pre.csv"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d  # noqa: E402
from nex.winners import load as load_winners  # noqa: E402

W = load_winners("cache/winners.csv")
rows = []
for day in sys.argv[1:]:
    for hh in range(24):
        f = d.REC / day / f"pm-{hh:02d}.bin"
        if not f.exists():
            continue
        pm = np.fromfile(f, d.PM_DT)
        pm = pm[(pm["tf"] == 5) & (pm["b"] > 0) & (pm["k"] > 0)]
        pm = pm[pm["x"].astype(np.int64) < pm["e"].astype(np.int64) * 1000]
        for ai in range(5):
            P = pm[pm["a"] == ai]
            for e in np.unique(P["e"]):
                p = P[P["e"] == e]
                p = p[np.argsort(p["x"], kind="stable")]
                x = p["x"].astype(np.int64)
                win = W.get(f"{d.ASSETS[ai]}-updown-5m-{int(e)}")
                if win is None:
                    continue
                for S in (30, 10, 2):
                    j = np.searchsorted(x, (int(e) - S) * 1000, "right") - 1
                    if j < 0 or x[j] < (int(e) - S - 5) * 1000:
                        continue
                    rows.append((day, d.ASSETS[ai], int(e), S, p["b"][j] / 100, p["k"][j] / 100, int(win == "UP")))
pd.DataFrame(rows, columns=["day", "asset", "e", "S", "b", "k", "up"]).to_csv("cache/b7_pre.csv", index=False)
