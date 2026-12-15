"""B1 lead-lag: signed move of the Polymarket mid (favoured token, exchange time) around the Binance trade that completes
a >= BP bp / 500 ms move, from cache/decay/ll-<day>.csv (sums over signals, 10 ms steps, baseline T - 1000 ms).
Usage: python nex/ll_report.py cache/decay
"""

import glob
import sys

import numpy as np
import pandas as pd

OFF = (-500, -200, -100, -50, -20, 0, 20, 50, 100, 150, 200, 300, 500, 1000)


def main(dirn):
    x = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{dirn}/ll-*.csv"))], ignore_index=True)
    x = x[x.reg != "pause"]
    x["regime"] = np.where(x.reg == "legacy", "legacy", "nex")
    cols = [c for c in x.columns if c.lstrip("-").isdigit()]
    g = x.groupby(["asset", "tf", "bp", "regime"])[["n"] + cols].sum()
    print("Mean signed mid move since T-1000 ms (c), and in brackets the share of the T-1000..T+1000 move done by then")
    print("| asset | tf | bp | regime | n | move to +1 s (c) | " + " | ".join(f"{o:+d}" for o in OFF if o != 1000) + " |")
    print("|---|---|---|---|---|---|" + "---|" * (len(OFF) - 1))
    for (a, tf, bp, rg), r in g.iterrows():
        if r.n < 30:
            continue
        tot = r["1000"] / r.n / 100
        cell = lambda o: f"{r[str(o)] / r.n / 100:+.2f} ({r[str(o)] / r['1000']:.0%})" if r["1000"] else "nan"  # noqa: E731
        print(f"| {a} | {tf} | {bp} | {rg} | {int(r.n)} | {tot:+.2f} | " + " | ".join(cell(o) for o in OFF if o != 1000) + " |")


if __name__ == "__main__":
    main(sys.argv[1])
