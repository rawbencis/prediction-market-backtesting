"""A2 live test, second view: lag per minute per socket, stall episodes, and what a fresh socket sees during a stall.
Usage: python nex/layout_minutes.py cache/ws_layout/run1
"""

import sys

import numpy as np
import pandas as pd

DT = np.dtype([("c", "u1"), ("k", "u1"), ("l", "<i8"), ("x", "<i8"), ("seq", "<u4"), ("bb", "<u2"), ("ba", "<u2"), ("n", "<u2")])


def main(base):
    parts = {r: np.fromfile(f"{base}{r}.bin", DT) for r in "ABC"}
    out = {}
    for r, p in parts.items():
        p = p[p["k"] == 0]
        f = pd.DataFrame({"m": pd.to_datetime(p["l"] // 60_000_000 * 60, unit="s").strftime("%H:%M"), "lag": p["l"] / 1000 - p["x"]})
        g = f.groupby("m").lag
        out[r + " p10"], out[r + " p50"], out[r + " p90"] = g.quantile(0.1).round(0), g.median().round(0), g.quantile(0.9).round(0)
        if r == "A":
            out["frames/s"] = (g.size() / 60).round(0)
    t = pd.DataFrame(out)
    print("Lag per minute (ms), price_change frames of the BTC 5m UP token")
    print(t.to_string())
    a = t["A p10"]
    st = a > 1000
    print(f"\nminutes: {len(t)}; with the best 10% of frames > 1 s late on A (stall): {int(st.sum())}; on all three sockets: {int(((t['A p10'] > 1000) & (t['B p10'] > 1000) & (t['C p10'] > 1000)).sum())}")
    print(f"outside stalls: A p50 median {t['A p50'][~st].median():.0f}, p90 median {t['A p90'][~st].median():.0f}; B p50 {t['B p50'][~st].median():.0f}, p90 {t['B p90'][~st].median():.0f}; C p50 {t['C p50'][~st].median():.0f}, p90 {t['C p90'][~st].median():.0f}")
    print(f"in stalls: A p10 median {t['A p10'][st].median():.0f}, p50 {t['A p50'][st].median():.0f}, p90 {t['A p90'][st].median():.0f}")
    # fresh sockets: after each gap of > 2 s in a socket's frames (reconnect or new 5-minute market), the first frames
    print("\nFirst frames after a silence of > 2 s on a socket (reconnect or new market): local time, kind of first frame, lag of the first 20 price_change frames (median)")
    for r, p in parts.items():
        p = p[p["k"] != 9]
        gap = np.flatnonzero(np.diff(p["l"]) > 2e6) + 1
        rows = []
        for i in gap[:40]:
            q = p[i : i + 400]
            pc = q[q["k"] == 0][:20]
            bk = q[q["k"] == 1][:1]
            rows.append(f"{pd.to_datetime(int(p['l'][i]) // 1_000_000, unit='s').strftime('%H:%M:%S')} k{p['k'][i]} "
                        f"book-lag {int(bk['l'][0] / 1000 - bk['x'][0]) if len(bk) else 'na'} pc-lag {int(np.median(pc['l'] / 1000 - pc['x'])) if len(pc) else 'na'}")  # fmt: skip
        print(r, "|", "; ".join(rows))


if __name__ == "__main__":
    main(sys.argv[1])
