"""Post-hoc diagnostic (dev only, never picked): is Lighter's 15m favourite underpriced at the ask?
Every 10 s of each window, each side's best ask from the last valid row; net = 1{side wins} - ask - fee.
python3 tl1/calib_curve.py DAY0 DAY1 -> tl1/out/calib_curve.csv"""
import sys
from datetime import date, timedelta
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lp_arb" / "frozen_code"))
sys.path.insert(0, str(HERE))
from lighter_eval import LB_DT  # noqa
from records import outcomes, DATA, ASSET  # noqa
import calendar

d0, d1 = date.fromisoformat(sys.argv[1]), date.fromisoformat(sys.argv[2])
assert d1 < date(2026, 11, 21), "dev only"
res = outcomes()
rows = []
d = d0
while d <= d1:
    z = calendar.timegm(d.timetuple()[:3] + (0, 0, 0))
    for h in range(24):
        p = DATA / d.isoformat() / f"lb-{h:02d}.bin"
        if not p.exists():
            continue
        B = np.fromfile(p, LB_DT)
        B = B[(B["tf"] == 15) & (B["b1"] > 0) & (B["k1"] > 0)]
        for q in range(4):
            e = z + h * 3600 + q * 900
            for a in (0, 1):
                ok = res.get((ASSET[a], e))
                if ok is None:
                    continue
                w = B[(B["a"] == a) & (B["e"] == e) & (B["l"] >= e * 10**6) & (B["l"] < (e + 900) * 10**6)]
                if not len(w):
                    continue
                w = w[np.argsort(w["l"])]
                ts = (e + np.arange(0, 900, 10)) * 10**6
                j = np.searchsorted(w["l"], ts, "right") - 1
                k = j >= 0
                j, tsk = j[k], ts[k]
                up_ask, up_bid = w["k1"][j] / 1e4, w["b1"][j] / 1e4
                sp = up_ask - up_bid
                ml = ((e + 900) * 10**6 - tsk) / 60e6
                for side, ask, win in (("up", up_ask, int(ok)), ("down", 1 - up_bid, int(not ok))):
                    rows.append(pd.DataFrame(dict(day=d.isoformat(), asset=ASSET[a], epoch=e, side=side, ask=ask, spread=sp, min_left=ml, win=win)))
    d += timedelta(days=1)
df = pd.concat(rows, ignore_index=True)
df["net"] = df.win - df.ask - 0.01 * df.ask * (1 - df.ask)
bands = [0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95]
df["band"] = pd.cut(df.ask, bands, right=False)
ep = np.unique(df.epoch); rng = np.random.default_rng(20261130)
W = rng.multinomial(len(ep), np.full(len(ep), 1 / len(ep)), size=2000).astype(np.float32)
out = []
for sg, sv in (("<=2", .02), ("<=4", .04), ("any", 9)):
    for tb, (lo_, hi_) in (("[15,10)", (10, 16)), ("[10,5)", (5, 10)), ("[5,2)", (2, 5)), ("all[15,2)", (2, 16))):
        for sc in ("btc", "eth", "pooled"):
            g0 = df[(df.spread <= sv + 1e-9) & (df.min_left >= lo_) & (df.min_left < hi_) & ((df.asset == sc) | (sc == "pooled"))]
            for b, g in g0.groupby("band", observed=True):
                ix = np.searchsorted(ep, g.epoch.values)
                s = np.bincount(ix, g.net.values, len(ep)); n = np.bincount(ix, None, len(ep))
                r = (W @ s) / (W @ n) * 100
                out.append(dict(spread=sg, time=tb, scope=sc, ask_band=f"{b.left*100:.0f}-{b.right*100:.0f}", samples=len(g),
                                windows=int((n > 0).sum()), mean_ask_c=g.ask.mean() * 100, win=g.win.mean(),
                                net_c=g.net.mean() * 100, lo=np.nanpercentile(r, 5), hi=np.nanpercentile(r, 95)))
o = pd.DataFrame(out); o.to_csv(HERE / "out" / "calib_curve.csv", index=False)
pd.set_option("display.width", 200)
print(o[(o.time == "all[15,2)") & (o.scope == "pooled")].round(2).to_string(index=False))
