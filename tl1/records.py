"""Build TL1 records for one UTC day of Lighter 15m (or, with --tf 60, TL1H 1h) data, one hour file at a time.

python3 tl1/records.py DAY [DAY ...]   -> tl1/out/records/DAY.parquet
Refuses epochs >= 2026-11-28 00:00 UTC (holdout B, closed) unless --allow-holdout-b.
"""
import argparse, calendar, csv, sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lp_arb" / "frozen_code"))
from lighter_eval import LB_DT, LT_DT  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sim import simulate_window  # noqa: E402

DATA = Path.home() / "lighter-data"
OUT = Path(__file__).parent / "out" / "records"
CLOSED_FROM = calendar.timegm((2026, 11, 28, 0, 0, 0))
ASSET = {0: "btc", 1: "eth"}
ALLOW_B = False
TF = 15
TL1H_PICK = Path(__file__).resolve().parents[1] / "frozen" / "TL1H_pick.json"
TL1H_DEV_END = "2026-12-20"


def outcomes():
    mk = {}
    with open(DATA / "lighter_markets.csv") as f:
        for r in csv.DictReader(f, ["asset", "tf", "epoch", "market_id", "trade_start_ms", "trade_end_ms"]):
            if r["tf"] == str(TF):
                mk[r["market_id"]] = (r["asset"], int(r["epoch"]))
    res = {}
    with open(DATA / "lighter_outcomes.csv") as f:
        for r in csv.DictReader(f, ["market_id", "status", "outcome", "local_s"]):
            if r["market_id"] in mk and r["outcome"] in ("1", "2"):
                a, e = mk[r["market_id"]]
                if e < CLOSED_FROM or ALLOW_B or TF == 60:
                    res[(a, e)] = r["outcome"] == "2"
    return res


def load(path, dt):
    return np.fromfile(path, dtype=dt, count=path.stat().st_size // dt.itemsize) if path.exists() else np.zeros(0, dt)


def day(d, res, gate=None):
    y, m, dd = map(int, d.split("-"))
    d0 = calendar.timegm((y, m, dd, 0, 0, 0))
    if TF == 15 and d0 >= CLOSED_FROM and not ALLOW_B:
        raise SystemExit(f"{d}: holdout B is closed")
    if TF == 60 and d > TL1H_DEV_END and not TL1H_PICK.exists():
        raise SystemExit(f"{d}: TL1H holdout is closed until frozen/TL1H_pick.json is committed")
    recs, missing = [], 0
    for h in range(24):
        B = load(DATA / d / f"lb-{h:02d}.bin", LB_DT)
        T = load(DATA / d / f"lt-{h:02d}.bin", LT_DT)
        B, T = B[B["tf"] == TF], T[T["tf"] == TF]
        for q in range(60 // TF):
            e = d0 + h * 3600 + q * TF * 60
            for a in (0, 1):
                ok = res.get((ASSET[a], e))
                if ok is None:
                    missing += 1
                    continue
                Bw = B[(B["a"] == a) & (B["e"] == e)]
                Tw = T[(T["a"] == a) & (T["e"] == e)]
                recs += simulate_window(Bw, Tw, e, ok, asset=a, trig_spread_max=gate, win_s=TF * 60)
        del B, T
    df = pd.DataFrame(recs)
    df["day"] = d
    df["asset"] = df["asset"].map(ASSET)
    return df, missing


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("days", nargs="+")
    ap.add_argument("--allow-holdout-b", action="store_true")
    ap.add_argument("--tf", type=int, default=15, choices=[15, 60])
    ap.add_argument("--data", type=Path, help="default ~/lighter-data (15m) or ~/lighter-data-1h (60)")
    ap.add_argument("--trig-spread-max-c", type=int, help="post-hoc diagnostic: spread gate inside the trigger (c); writes out/records_g<c>/")
    a = ap.parse_args()
    ALLOW_B = a.allow_holdout_b
    TF = a.tf
    DATA = a.data or (Path.home() / ("lighter-data" if TF == 15 else "lighter-data-1h"))
    if TF == 60:
        OUT = OUT.parent / "records_1h"
    if a.trig_spread_max_c is not None:
        OUT = OUT.parent / (f"records_g{a.trig_spread_max_c}" + ("_1h" if TF == 60 else ""))
        gate = a.trig_spread_max_c * 100
    else:
        gate = None
    OUT.mkdir(parents=True, exist_ok=True)
    res = outcomes()
    for d in a.days:
        if TF == 15 and a.trig_spread_max_c is not None and d >= "2026-11-21":
            raise SystemExit("diagnostic is dev-only")
        df, miss = day(d, res, gate)
        df.to_parquet(OUT / f"{d}.parquet")
        print(d, "records", len(df), "windows", df[["asset", "epoch"]].drop_duplicates().shape[0], "no-outcome windows", miss, flush=True)
