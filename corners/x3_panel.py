"""X3 (frozen/X3_plan.json): per-second panel of UP bid/ask and the Binance fair z for the 5m windows of all five assets.
Output: <out>/panel-<day>.npz with e [W], bid, ask [W, 5, 300] (1e-4 $, 0 = none), bs, ks (touch sizes), d [W, 5, 300] (nan = none).
Usage: python corners/x3_panel.py --days 2026-11-20..2026-11-29 --out cache/x3
"""

import argparse
import datetime as dt
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "corners"))
import dsim as d  # noqa: E402
from x1_catchup import grid  # noqa: E402

SEC = np.arange(300)


def day_panel(day, rec):
    t0, G = grid(day, rec)
    E, B, K, BS, KS, D = [], [], [], [], [], []
    for hh in range(24):
        f = rec / day / f"pm-{hh:02d}.bin"
        if not f.exists():
            continue
        pm = np.fromfile(f, d.PM_DT)
        pm = pm[pm["tf"] == 5]
        for e in range(t0 + hh * 3600, t0 + hh * 3600 + 3600, 300):
            s0 = e - t0
            if s0 < 1860:
                continue
            m = pm[pm["e"] == e]
            b, k, bs, ks = (np.zeros((5, 300), t) for t in ("u2", "u2", "f4", "f4"))
            ok = True
            for a in range(5):
                r = m[m["a"] == a]
                if not len(r):
                    ok = False
                    break
                r = r[np.argsort(r["x"], kind="stable")]
                i = np.searchsorted(r["x"], (e + SEC) * 1000, "left") - 1
                v = i >= 0
                j = np.maximum(i, 0)
                b[a], k[a], bs[a], ks[a] = np.where(v, r["b"][j], 0), np.where(v, r["k"][j], 0), np.where(v, r["bs"][j], 0), np.where(v, r["ks"][j], 0)
            if not ok:
                continue
            Kp = np.nanmean(G[:, s0 - 59 : s0 + 1], axis=1)
            sd = np.nanstd(np.diff(np.log(G[:, s0 - 1800 : s0 + 1 : 10]), axis=1), axis=1)
            P = G[:, s0 + SEC]
            with np.errstate(divide="ignore", invalid="ignore"):
                dd = np.log(P / Kp[:, None]) / (sd[:, None] * np.sqrt((300 - SEC) / 10.0)[None, :])
            E.append(e), B.append(b), K.append(k), BS.append(bs), KS.append(ks), D.append(dd.astype("f4"))
    return dict(e=np.array(E, "i8"), bid=np.array(B), ask=np.array(K), bs=np.array(BS), ks=np.array(KS), d=np.array(D))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", required=True)
    ap.add_argument("--rec", type=Path, default=d.REC)
    ap.add_argument("--out", default="cache/x3")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    d0, d1 = (dt.date.fromisoformat(x) for x in a.days.split(".."))
    day = d0
    while day <= d1:
        ds = day.isoformat()
        if (a.rec / ds).exists() and not (out / f"panel-{ds}.npz").exists():
            p = day_panel(ds, a.rec)
            np.savez_compressed(out / f"panel-{ds}.npz", **p)
            print(ds, len(p["e"]), "windows", flush=True)
        day += dt.timedelta(days=1)


if __name__ == "__main__":
    main()
