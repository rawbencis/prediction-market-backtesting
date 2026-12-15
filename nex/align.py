"""A3: print-to-book alignment (dsim.match_times), legacy vs NEX, on sample hours.
Per print: the book row at or before the print's timestamp (<= 100 ms back) where the print's level lost about the
print's size or vanished. Reports the share matched and the offset print time - book row time.
Usage: python nex/align.py 2026-12-11:14 2026-12-14:14 [--assets btc,eth] [--tf 5]
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    assets = sys.argv[sys.argv.index("--assets") + 1].split(",") if "--assets" in sys.argv else ["btc", "eth"]
    tf = int(sys.argv[sys.argv.index("--tf") + 1]) if "--tf" in sys.argv else 5
    print("| day:hour | asset | tf | prints | matched to a book row | offset ms p10 / p25 / p50 / p75 / p90 / p99 | offset = 0 | book rows at the print's own ms |")
    print("|---|---|---|---|---|---|---|---|")
    for a in args:
        day, hh = a.split(":")
        pm = np.fromfile(d.REC / day / f"pm-{hh}.bin", d.PM_DT)
        tr = np.fromfile(d.REC / day / f"tr-{hh}.bin", d.TR_DT)
        for asset in assets:
            ai = d.ASSETS.index(asset)
            pt, tt = pm[(pm["a"] == ai) & (pm["tf"] == tf)], tr[(tr["a"] == ai) & (tr["tf"] == tf)]
            lag, n, same = [], 0, 0
            for e in np.unique(tt["e"]):
                m = d.mk_market(pt[pt["e"] == e], tt[tt["e"] == e])
                P = m["pr"]
                n += len(P["x"])
                lag += list((P["x_print"] - P["x"])[P["matched"]])
                same += int(np.isin(P["x_print"], m["book"]["x"]).sum())
            lag = np.array(lag)
            if n:
                print(f"| {a} | {asset} | {tf} | {n:,} | {len(lag) / n:.1%} | {' / '.join(f'{v:.0f}' for v in np.percentile(lag, [10, 25, 50, 75, 90, 99]))} | {np.mean(lag == 0):.1%} | {same / n:.1%} |")


if __name__ == "__main__":
    main()
