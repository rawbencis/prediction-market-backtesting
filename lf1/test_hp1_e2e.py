"""End-to-end test of the HP1 forward path on synthetic recorder files (no real data):
writes 8 synthetic days (2 hours each, BTC only, 1h book lagging 3 s) into TMP/{d15,d1h}, runs pair.py run + hp1_analyze.py dev/hold.
python3 lf1/test_hp1_e2e.py TMPDIR"""
import csv, subprocess, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import d0, LB_DT, LT_DT, LC_DT  # noqa: E402
from pair import synth_hour  # noqa: E402

tmp = Path(sys.argv[1])
d15, d1h, out, fz = tmp / "d15", tmp / "d1h", tmp / "out", tmp / "frozen"
for p in (d15, d1h, out, fz):
    p.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(5)
days = [f"2030-01-{i:02d}" for i in range(1, 9)]
mk15, mk1, oc15, oc1 = [], [], [], []
mid = 100
for day in days:
    z = d0(day)
    for dd in (d15, d1h):
        (dd / day).mkdir(exist_ok=True)
    for h in range(24):
        for k in ("lb", "lt", "lc"):
            for dd in (d15, d1h):
                (dd / day / f"{k}-{h:02d}.bin").write_bytes(b"")
    for h in (5, 6):
        T = z + h * 3600
        B1, B15, C, K1, K2, u1, u15, pt, sg = synth_hour(rng, T, 3.0, near=True)
        u15 = bool(C["c"][C["ts"] == T + 3600][0] >= K2)
        B1["tf"], B15["tf"] = 60, 15
        # the 15m strike candle must equal K2: overwrite the candle at T + 2700
        C["c"][C["ts"] == T + 2700] = K2
        for name, X, dd in (("lb", B1, d1h), ("lb", B15, d15)):
            with open(dd / day / f"{name}-{h:02d}.bin", "ab") as f:
                f.write(X.tobytes())
        prev_h = C[C["ts"] < T]
        cur = C[C["ts"] >= T]
        with open(d15 / day / f"lc-{h:02d}.bin", "ab") as f:
            f.write(cur.tobytes())
        with open(d15 / day / f"lc-{h - 1:02d}.bin", "ab") as f:
            f.write(prev_h.tobytes())
        mk1.append(("btc", 60, T, mid, 0, 0)); oc1.append((mid, "settled", 2 if u1 else 1, 0)); mid += 1
        mk15.append(("btc", 15, T + 2700, mid, 0, 0)); oc15.append((mid, "settled", 2 if u15 else 1, 0)); mid += 1
for dd, mk, oc in ((d15, mk15, oc15), (d1h, mk1, oc1)):
    with open(dd / "lighter_markets.csv", "w") as f:
        csv.writer(f).writerows(mk)
    with open(dd / "lighter_outcomes.csv", "w") as f:
        csv.writer(f).writerows(oc)
py = [sys.executable, str(Path(__file__).resolve().parent / "pair.py")]
an = [sys.executable, str(Path(__file__).resolve().parent / "hp1_analyze.py")]
common = ["--data15", str(d15), "--data1h", str(d1h), "--out", str(out)]
r = subprocess.run(py + ["run", *days, "--mode", "dev", *common], capture_output=True, text=True)
print(r.stdout[-800:], r.stderr[-2000:])
r = subprocess.run(an + ["dev", "--days", *days, "--out", str(out), "--frozen", str(fz)], capture_output=True, text=True)
print(r.stdout[-3000:], r.stderr[-2000:])
print(sorted(p.name for p in fz.iterdir()))
