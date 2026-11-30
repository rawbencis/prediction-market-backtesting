"""Part B.2: summarise a short read-only recording of 1h and 15m Lighter books over the same minutes.
python3 tl1/snapshot.py DIR -> table (time-weighted over each market's live seconds inside its window)."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lp_arb" / "frozen_code"))
from lighter_eval import LB_DT, LT_DT  # noqa

root = Path(sys.argv[1])
B = np.concatenate([np.fromfile(f, LB_DT) for f in sorted(root.glob("*/lb-*.bin"))])
T = np.concatenate([np.fromfile(f, LT_DT) for f in sorted(root.glob("*/lt-*.bin"))])
t0, t1 = B["l"].min(), B["l"].max()
print(f"span {(t1 - t0) / 60e6:.1f} min, {pd.to_datetime(t0 // 1000, unit='ms')} .. {pd.to_datetime(t1 // 1000, unit='ms')} UTC")
rows = []
for tf in (60, 15):
    for a in (0, 1):
        m = (B["tf"] == tf) & (B["a"] == a)
        dur = two = tight = 0.0
        sp, bsz, ksz, w = [], [], [], []
        for e in np.unique(B["e"][m]):
            x = B[m & (B["e"] == e)]
            x = x[np.argsort(x["l"])]
            lo, hi = max(int(e) * 10**6, t0), min((int(e) + tf * 60) * 10**6, t1)
            if hi <= lo:
                continue
            l = np.clip(x["l"], lo, hi)
            d = np.diff(np.append(l, hi)) / 1e6
            dur += d.sum()
            ok = (x["b1"] > 0) & (x["k1"] > 0)
            two += d[ok].sum()
            s = (x["k1"].astype(int) - x["b1"]) / 100
            tight += d[ok & (s <= 2)].sum()
            sp += list(s[ok]); bsz += list(x["b1s"][ok]); ksz += list(x["k1s"][ok]); w += list(d[ok])
        tm = (T["tf"] == tf) & (T["a"] == a)
        tt = T[tm]
        _, ui = np.unique(tt["id"], return_index=True)
        tt = tt[ui]
        def wq(v):
            if not w: return np.nan
            o = np.argsort(v); c = np.cumsum(np.array(w)[o]); return float(np.array(v)[o][np.searchsorted(c, c[-1] / 2)])
        rows.append(dict(tf="1h" if tf == 60 else "15m", asset=["btc", "eth"][a], market_secs=round(dur), two_sided=two / dur if dur else np.nan,
                         spread_med_c=wq(sp), share_le2c=tight / dur if dur else np.nan, bid_size_med=wq(bsz), ask_size_med=wq(ksz),
                         trades=len(tt), trades_per_min=len(tt) / ((t1 - t0) / 60e6), usd=float((tt["p"] / 1e4 * tt["s"]).sum()),
                         book_rows=int(m.sum())))
pd.set_option("display.width", 200)
print(pd.DataFrame(rows).round(3).to_string(index=False))
