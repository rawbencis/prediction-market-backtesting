"""TL1 validation V1/V2 (synthetic, same simulator) and V3/V4 (recorded dev data).

python3 tl1/validate.py synth [N]       -> V1, V2
python3 tl1/validate.py v3 DAY [DAY..]  -> outcomes vs Chainlink, Up ask + Down ask + fees >= $1
"""
import calendar, csv, sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import norm

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lp_arb" / "frozen_code"))
from lighter_eval import LB_DT, LC_DT  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sim import simulate_window, fee, LEVELS  # noqa: E402

DATA = Path.home() / "lighter-data"
K = "D300_l0_q5"


def synth_window(rng, e, plant=0.0, step_ms=250):
    n = 900_000 // step_ms
    t = np.arange(n) * step_ms / 1000.0
    W = np.concatenate([[0.0], np.cumsum(rng.standard_normal(n - 1) * np.sqrt(step_ms / 1000.0))])
    p = norm.cdf(W / np.sqrt(900.0 - t + 1e-9))
    if plant:
        d = p - 0.5
        mid = np.where(np.abs(d) > plant, p - plant * np.sign(d), 0.5)
    else:
        mid = p
    m = np.rint(mid * 1e4).astype(np.int64)
    bid = np.clip(m - 100, 300, 9500)
    ask = bid + 200
    B = np.zeros(n, LB_DT)
    B["l"] = e * 1_000_000 + (t * 1e6).astype(np.int64)
    B["x"] = B["l"] // 1000
    B["e"] = e
    B["tf"] = 15
    for i in (1, 2, 3):
        B[f"b{i}"] = bid - 100 * (i - 1)
        B[f"k{i}"] = ask + 100 * (i - 1)
        B[f"b{i}s"] = 100.0
        B[f"k{i}s"] = 100.0
    up_won = W[-1] + rng.standard_normal() * np.sqrt(step_ms / 1000.0) >= 0
    l = B["l"].astype(np.int64)
    ptrue = lambda q: p[np.clip(np.searchsorted(l, q + 2000, "right") - 1, 0, n - 1)]
    return B, bool(up_won), ptrue


def run_synth(N, plant, seed):
    rng = np.random.default_rng(seed)
    recs, prev = [], None
    for w in range(N):
        e = 1_700_000_000 + w * 900
        B, up, pt = synth_window(rng, e, plant)
        rs = simulate_window(B, None, e, up, p_true=pt)
        bias = None if prev is None else ("up" if prev else "down")
        rsd = int(rng.integers(2))
        for r in rs:
            r["S1"] = bias
            r["R"] = "up" if rsd else "down"
        recs += rs
        prev = up
    return pd.DataFrame(recs)


def boot_c(pnl, sh, cl, B=1000, seed=1):
    g = pd.DataFrame({"p": pnl, "s": sh, "c": cl}).groupby("c").sum()
    rng = np.random.default_rng(seed)
    w = rng.multinomial(len(g), np.full(len(g), 1 / len(g)), size=B)
    r = (w @ g["p"].values) / (w @ g["s"].values) * 100
    return np.percentile(r, [5, 95])


def synth(N):
    for name, plant in (("V1 calibrated", 0.0), ("V2 planted +3pt", 0.03)):
        df = run_synth(N, plant, seed=7 if plant else 5)
        f = df[df[f"{K}_qty"] > 0]
        print(f"\n{name}: windows {N}, records {len(df)}, fills {len(f)} (fill rate {len(f)/len(df):.3f})")
        print("level | fills | net c/sh (realised) [90% CI] | net c/sh (true p at match) | expected -(hs+fee) | +plant | diff (true p) c")
        for L in LEVELS:
            g = f[f.level == L]
            sh = g[f"{K}_qty"].sum()
            real = g[f"{K}_pnl"].sum() / sh * 100
            exp_ = g[f"{K}_epnl"].sum() / sh * 100
            cost = -(1.0 + g[f"{K}_fee"].sum() / sh * 100)
            lo, hi = boot_c(g[f"{K}_pnl"], g[f"{K}_qty"], g["epoch"])
            target = cost + 100 * plant
            print(f"{L} | {len(g)} | {real:+.2f} [{lo:+.2f}, {hi:+.2f}] | {exp_:+.3f} | {cost:+.3f} | {target:+.3f} | {exp_ - target:+.3f}")
        for b in ("S1", "R"):
            g = f[f[b].notna()]
            on, off = g[g.side == g[b]], g[g.side != g[b]]
            d = on[f"{K}_pnl"].sum() / on[f"{K}_qty"].sum() * 100 - off[f"{K}_pnl"].sum() / off[f"{K}_qty"].sum() * 100
            de = on[f"{K}_epnl"].sum() / on[f"{K}_qty"].sum() * 100 - off[f"{K}_epnl"].sum() / off[f"{K}_qty"].sum() * 100
            ep = np.unique(g["epoch"])
            rng = np.random.default_rng(3)
            ag = lambda x: x.groupby("epoch")[[f"{K}_pnl", f"{K}_qty"]].sum().reindex(ep, fill_value=0).values
            A, Z = ag(on), ag(off)
            w = rng.multinomial(len(ep), np.full(len(ep), 1 / len(ep)), size=1000)
            bd = ((w @ A[:, 0]) / (w @ A[:, 1]) - (w @ Z[:, 0]) / (w @ Z[:, 1])) * 100
            lo, hi = np.percentile(bd, [5, 95])
            print(f"bias {b} minus mirror: realised {d:+.2f}c [90% CI {lo:+.2f}, {hi:+.2f}] (window-clustered), true-p {de:+.3f}c")


def v3(days):
    mk = {}
    with open(DATA / "lighter_markets.csv") as f:
        for r in csv.DictReader(f, ["asset", "tf", "epoch", "market_id", "trade_start_ms", "trade_end_ms"]):
            if r["tf"] == "15":
                mk[r["market_id"]] = (int(r["asset"] == "eth"), int(r["epoch"]))
    oc = {}
    with open(DATA / "lighter_outcomes.csv") as f:
        for r in csv.DictReader(f, ["market_id", "status", "outcome", "local_s"]):
            if r["market_id"] in mk and r["outcome"] in ("1", "2"):
                oc[mk[r["market_id"]]] = r["outcome"] == "2"
    px = {}
    crossed = rows = 0
    worst = 9e9
    for d in days:
        for h in range(24):
            p = DATA / d / f"lc-{h:02d}.bin"
            if p.exists():
                c = np.fromfile(p, LC_DT)
                for a, ts, cl in zip(c["a"], c["ts"], c["c"]):
                    px.setdefault((int(a), int(ts)), float(cl))
            p = DATA / d / f"lb-{h:02d}.bin"
            if p.exists():
                B = np.fromfile(p, LB_DT)
                B = B[(B["tf"] == 15) & (B["b1"] > 0) & (B["k1"] > 0)]
                upask, dnask = B["k1"] / 1e4, 1 - B["b1"] / 1e4
                tot = upask + dnask + fee(upask) + fee(dnask)
                rows += len(B)
                crossed += int((tot < 1 - 1e-9).sum())
                if len(B):
                    worst = min(worst, float(tot.min()))
    d0 = calendar.timegm(tuple(map(int, days[0].split("-"))) + (0, 0, 0))
    d1 = calendar.timegm(tuple(map(int, days[-1].split("-"))) + (0, 0, 0)) + 86400
    for off, name in ((0, "candle ts = e"), (-1, "candle ts = e - 1")):
        n = agree = nodata = 0
        for (a, e), up in oc.items():
            if not (d0 <= e < d1):
                continue
            s, t = px.get((a, e + off)), px.get((a, e + 900 + off))
            if s is None or t is None:
                nodata += 1
                continue
            n += 1
            agree += int((t >= s) == up)
        print(f"V3 outcomes vs Chainlink end >= start ({name}): {agree}/{n} = {agree / max(n, 1):.4f}; windows without both candles {nodata}")
    print(f"V3 book: valid rows {rows}, rows with Up ask + Down ask + fees < $1: {crossed}; min total {worst:.4f}")


if __name__ == "__main__":
    if sys.argv[1] == "synth":
        synth(int(sys.argv[2]) if len(sys.argv) > 2 else 3000)
    else:
        v3(sys.argv[2:])
