"""B2: who trades the up/down markets before and after the cut-over, from the Data API census (act rows written by
updown-act-poll: one row per fill and wallet; taker rows carry fee > 0) and settlement winners. Read-only.

  wallets   per day/regime/wallet/role (taker, maker): fills, shares, $ notional, settled P&L $ (after taker fee)
            -> cache/takers/wal-<day>.csv ; distributions of taker fills -> cache/takers/dist-<day>.csv
  fast      takers whose fill prints 0-500 ms after a Binance USD-M move of >= 4 bp (signals from nex/decay_all.py):
            census taker rows are joined to trade prints (ms time) on window, token, side, price, size and second
            (NEX prints carry no transaction hash), unique matches only -> cache/takers/fast-<day>.csv
Census trade time is in whole seconds; regimes are cut at 2026-12-14 06:00 / 08:05 UTC on that time.
Usage: python nex/takers.py wallets --days 2026-12-09..2026-12-15
       python nex/takers.py fast --days 2026-12-11..2026-12-14 --sig cache/decay
"""

import argparse
import datetime as dt
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dsim as d
from act_rec import ACT_DT
from nex.scan import LEFT, days, regime
from nex.winners import load as load_winners

ADT = np.dtype(ACT_DT)


def act_day(rec, day):
    parts = [np.fromfile(f, ADT) for f in sorted((rec / day).glob("act-*.bin"))]
    return act_frame(np.concatenate(parts) if parts else np.zeros(0, ADT))


def act_frame(a):
    f = pd.DataFrame({"ts": a["ts"].astype(np.int64), "a": a["a"], "tf": a["tf"], "e": a["e"].astype(np.int64), "tok": a["tok"], "sd": a["sd"],
                      "p": a["p"].astype(float), "sz": a["sz"].astype(float), "fee": a["fee"].astype(float)})  # fmt: skip
    f["w"] = [x.hex() for x in a["w"]]
    f["reg"] = regime(f.ts.values * 1000)
    f["asset"] = np.array(d.ASSETS)[f.a.values]
    f["taker"] = f.fee > 0
    return f


def add_pnl(f, W):
    slug = f.asset + "-updown-" + f.tf.astype(str) + "m-" + f.e.astype(str)
    w = slug.map(W)
    won = np.where(w.isna(), np.nan, ((w == "UP") == (f.tok == 0)).astype(float))
    f["pnl"] = np.where(f.sd == 0, won - f.p, f.p - won) * f.sz - f.fee
    f["left"] = f.e + f.tf.astype(np.int64) * 60 - f.ts
    return f


def cmd_wallets(a):
    W = load_winners(a.winners)
    for day in days(a.days):
        if (a.out / f"wal-{day}.csv").exists() or not (a.rec / day).is_dir():
            continue
        gs, ts = [], []
        for hf in sorted((a.rec / day).glob("act-*.bin")):  # one hour file at a time (a whole day does not fit in 700 MB)
            f = add_pnl(act_frame(np.fromfile(hf, ADT)), W)
            if not len(f):
                continue
            f["role"] = np.where(f.taker, "taker", "maker")
            f["usd"] = f.p * f.sz
            f["sz_set"] = np.where(f.pnl.notna(), f.sz, 0.0)
            gs.append(f.groupby(["reg", "asset", "tf", "role", "w"]).agg(fills=("sz", "size"), sh=("sz", "sum"), usd=("usd", "sum"), pnl=("pnl", "sum"), sh_set=("sz_set", "sum")).reset_index())
            ts.append(f.loc[f.taker, ["reg", "asset", "tf", "sz", "p", "left"]])
        if not gs:
            continue
        g = pd.concat(gs).groupby(["reg", "asset", "tf", "role", "w"])[["fills", "sh", "usd", "pnl", "sh_set"]].sum().reset_index()
        g.insert(0, "day", day)
        g.round(4).to_csv(a.out / f"wal-{day}.csv", index=False)
        t = pd.concat(ts)
        f = g
        t = t.assign(lb=np.array(LEFT)[np.clip(np.searchsorted(LEFT, t.left.values, "right") - 1, 0, len(LEFT) - 2)], pb=(t.p * 10).astype(int).clip(0, 9) * 10)
        q = t.groupby(["reg", "asset", "tf"]).agg(fills=("sz", "size"), sh=("sz", "sum"), sz50=("sz", "median"), sz90=("sz", lambda v: v.quantile(0.9)),
                                                 p25=("p", lambda v: v.quantile(0.25)), p50=("p", "median"), p75=("p", lambda v: v.quantile(0.75)),
                                                 left25=("left", lambda v: v.quantile(0.25)), left50=("left", "median"), left75=("left", lambda v: v.quantile(0.75))).reset_index()  # fmt: skip
        q.insert(0, "day", day)
        q.round(3).to_csv(a.out / f"dist-{day}.csv", index=False)
        print(day, len(f), "rows", flush=True)


def cmd_fast(a):
    W = load_winners(a.winners)
    for day in days(a.days):
        sigf = Path(a.sig) / f"sig-{day}.csv"
        if (a.out / f"fast-{day}.csv").exists() or not sigf.exists():
            continue
        s = pd.read_csv(sigf, usecols=["reg", "asset", "tf", "bp", "T", "e", "tok", "ask"])
        s = s[(s.bp == a.bp) & (s.reg != "pause")]
        f = add_pnl(act_day(a.rec, day), W)
        f = f[f.taker]
        out = []
        tr = np.concatenate([np.fromfile(x, d.TR_DT) for x in sorted((a.rec / day).glob("tr-*.bin"))])
        t = pd.DataFrame({"x": tr["x"].astype(np.int64), "asset": np.array(d.ASSETS)[tr["a"]], "tf": tr["tf"], "e": tr["e"].astype(np.int64),
                          "tok": tr["tok"], "sd": tr["sd"], "pc": np.round(tr["p"] / 100).astype(int), "szc": np.round(tr["sz"].astype(float) * 100).astype(np.int64)})  # fmt: skip
        del tr
        t["sec"] = t.x // 1000
        f = f.assign(pc=np.round(f.p * 100).astype(int), szc=np.round(f.sz * 100).astype(np.int64))
        key = ["asset", "tf", "e", "tok", "sd", "pc", "szc", "sec"]
        t = t.drop_duplicates(key, keep=False)
        j = None
        for off in (0, 1, -1):  # census second vs print second
            m = f.assign(sec=f.ts + off).drop_duplicates(key, keep=False).merge(t[key + ["x"]], on=key, how="inner")
            j = m if j is None else pd.concat([j, m[~m.set_index(key[:-1] + ["ts", "w"]).index.isin(j.set_index(key[:-1] + ["ts", "w"]).index)]])
        print(day, f"taker rows {len(f)}, joined to a print {len(j)} ({len(j) / max(len(f), 1):.0%})", flush=True)
        # taker token: BUY tok, or SELL of the other token
        j["ttok"] = np.where(j.sd == 0, j.tok, 1 - j.tok)
        j["tpx"] = np.where(j.sd == 0, j.p, 1 - j.p)
        for (asset, tf), ss in s.groupby(["asset", "tf"]):
            jj = j[(j.asset == asset) & (j.tf == tf)].sort_values("x")
            if not len(jj):
                continue
            xs = jj.x.values
            for r in ss.itertuples():
                i0, i1 = np.searchsorted(xs, r.T - 200), np.searchsorted(xs, r.T + 500, "right")
                h = jj.iloc[i0:i1]
                h = h[(h.e == r.e) & (h.ttok == r.tok)]
                if len(h):
                    out.append(h.assign(dt=h.x - r.T, T=r.T, sreg=r.reg, seen=r.ask / 1e4)[["sreg", "asset", "tf", "e", "T", "dt", "w", "tpx", "seen", "sz", "pnl", "fee"]])
        if out:
            o = pd.concat(out).drop_duplicates(["asset", "tf", "e", "w", "dt", "tpx", "sz"])
            o.insert(0, "day", day)
            o.round(4).to_csv(a.out / f"fast-{day}.csv", index=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("wallets", "fast"))
    ap.add_argument("--days", required=True)
    ap.add_argument("--rec", type=Path, default=d.REC)
    ap.add_argument("--out", type=Path, default=Path("cache/takers"))
    ap.add_argument("--winners", default="cache/winners.csv")
    ap.add_argument("--sig", default="cache/decay")
    ap.add_argument("--bp", type=int, default=4)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    {"wallets": cmd_wallets, "fast": cmd_fast}[a.cmd](a)
