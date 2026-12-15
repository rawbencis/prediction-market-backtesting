"""Final forward reads on 2026-12-15 (run once after final_chain.sh and final2.sh). Usage: python nex/final_read.py > cache/final_read.txt"""

import glob
import subprocess
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, ".")
from nex.c1_report import boot

T03 = 1797303600000
PY = sys.executable


def sh(cmd, cwd="."):
    print(f"\n$ {cmd}", flush=True)
    print(subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True).stdout, flush=True)


print("== C11 H1, H2 (cache/decay11, T >= 03:00)")
sh(f"{PY} c11_report.py", cwd="nex")
print("== C11 H3 (cache/c11c): row xrp | 5 | no pull | 10")
sh(f"{PY} nex/c3b_maker.py --report cache/c11c | grep -E 'asset|xrp' | head -20")
print("== R3TN, 12-15 part and combined")
sh(f"{PY} nex/r3tn_report.py 1797292800000")
sh(f"{PY} nex/r3tn_report.py")
print("== C17h (cell D 0, TH 0.25, X 175)")
sh(f"{PY} nex/c15_deepmaker.py --report cache/c17h | grep -E 'orders sent|^\\| D|\\| 0 \\| 0.25 \\|'")
print("== C20 on NEX 12-15")
sh(f"{PY} nex/c20_prestart.py --report cache/c20/nex15.csv")
print("== C23 on NEX 12-15")
sh(f"{PY} nex/c23_prestart_bn.py --report cache/c23/nex15.csv")

print("== C25 / C25b (later-book value; forward = T >= 03:00; 00-02 was seen at settlement by C8)")
HS = {("btc", 5): 50, ("eth", 5): 53.5, ("eth", 15): 42.8}
d = pd.read_csv("cache/decay11/sig-2026-12-15.csv")
d = d[(d.reg != "pause") & (d.stale == 0) & (d.left >= 30)].sort_values("lrx")
d["k"] = d.groupby(["asset", "tf", "bp", "e"]).cumcount()
d = d[(d.k < 2) & d.win.notna()].copy()
d["a0"] = pd.to_numeric(d.ex_ask0, errors="coerce")
d = d[(d.a0 >= 1000) & (d.a0 <= 9000)]
d["cl"] = d.tf.astype(str) + "_" + d.e.astype(str)
print("| window | row | hold ms | signals | fills | settlement c [90% CI] | value at T+1 s c [90% CI] | T+5 s | T+30 s |")
print("|---|---|---|---|---|---|---|---|---|")
for wname, w in (("03:00-07:00 (forward)", d[d["T"] >= T03]), ("00:00-03:00 (seen at settlement)", d[d["T"] < T03])):
    for rname, sel in (("BTC 5m 4 bp", (w.asset == "btc") & (w.tf == 5) & (w.bp == 4)), ("ETH 5m 4 bp", (w.asset == "eth") & (w.tf == 5) & (w.bp == 4)),
                       ("ETH 5m+15m 8 bp", (w.asset == "eth") & (w.bp == 8))):  # fmt: skip
        h = w[sel]
        for hold in (150, 100):
            am, sz = pd.to_numeric(h[f"am{hold}"], errors="coerce"), pd.to_numeric(h[f"as{hold}"], errors="coerce")
            f = h[(am > 0) & (am <= h.a0 + 1000) & (am <= 9500) & (sz >= 5)].assign(px=am)
            if len(f) < 5:
                print(f"| {wname} | {rname} | {hold} | {len(h)} | {len(f)} | too few | | | |")
                continue
            p = f.px / 1e4
            fee = np.where(f.asset == "btc", 0.05, 0.01) * p * (1 - p)
            hs = np.array([HS[(a, t)] for a, t in zip(f.asset, f.tf)])
            v = ((f.win - p - fee) * 100).values
            lo, hi = boot(v, f.cl.values)
            cells = []
            for H in (1000, 5000, 30000):
                a = pd.to_numeric(f[f"at_{H}"], errors="coerce")
                ok = (a > 0).values
                mo = (((a - hs) / 1e4 - p - fee) * 100).values[ok]
                l2, h2 = boot(mo, f.cl.values[ok])
                cells.append(f"{mo.mean():+.2f} [{l2:+.2f}, {h2:+.2f}]")
            print(f"| {wname} | {rname} | {hold} | {len(h)} | {len(f)} | {v.mean():+.2f} [{lo:+.2f}, {hi:+.2f}] | " + " | ".join(cells) + " |")

print("\n== Feed lag on 12-15 by block (cache/scan15/lag-2026-12-15.csv); per market-minute")
for f in glob.glob("cache/scan15/lag-2026-12-15.csv"):
    x = pd.read_csv(f)
    x = x[(x.tf == 5) & (x.hour <= 6)]
    x["blk"] = np.where(x.hour <= 2, "00-02", "03-06")
    print("| hours | market | minutes | median p50 ms | median p90 ms | minutes with p90 > 250 ms | stalled minutes (p10 > 1 s) |")
    print("|---|---|---|---|---|---|---|")
    for (blk, a), g in x.groupby(["blk", "asset"]):
        print(f"| {blk} | {a} 5m | {len(g)} | {g.p50.median():.0f} | {g.p90.median():.0f} | {(g.p90 > 250).mean():.0%} | {(g.p10 > 1000).mean():.0%} |")
    print("by hour, BTC 5m stalled share:", {int(h): f"{(g.p10 > 1000).mean():.0%}" for h, g in x[x.asset == "btc"].groupby("hour")})
