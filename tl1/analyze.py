"""TL1 analysis over built records (no extra simulation).

python3 tl1/analyze.py dev  --from 2026-11-11 --to 2026-11-20          -> tl1/out/dev/*.csv, dev.md
python3 tl1/analyze.py hold --from 2026-11-21 --to 2026-11-27 --pick frozen/TL1_pick.json
"""
import argparse, calendar, csv, json, sys
from datetime import date, timedelta
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REC = HERE / "out" / "records"
DATA = Path.home() / "lighter-data"
SEED = 20261130
B = 2000
P = "D300_l0_q5"          # pick-universe entry
LEVELSPECS = {**{str(L): [L] for L in (55, 60, 65, 70, 75, 80)},
              "L55-75": [55, 60, 65, 70, 75], "L60+70": [60, 70], "L70-80": [70, 75, 80]}
TBS = {"[15,10)": (10, 15.01), "[10,5)": (5, 10), "[5,2)": (2, 5), "all[15,2)": (2, 15.01)}
SGS = {"<=2": 0.02, "<=4": 0.04, "any": 9.0}
BIASES = ["ANY", "R", "~R", "S1", "~S1", "M15", "~M15", "M60", "~M60", "M240", "~M240", "EMA", "~EMA", "D24", "~D24"]
SCOPES = ["btc", "eth", "pooled"]
AID = {"btc": 0, "eth": 1}
TF = 15
KLINES = HERE / "cache"
TBS_1H = {"[60,40)": (40, 60.01), "[40,20)": (20, 40), "[20,5)": (5, 20), "all[60,5)": (5, 60.01)}
BIASES_1H = ["ANY", "R", "~R", "S1", "~S1", "M60", "~M60", "M240", "~M240", "D24", "~D24"]
MIN_LEFT = 2  # never-picked bucket below this (5 for 1h)


def days(a, b):
    d, out = date.fromisoformat(a), []
    while d <= date.fromisoformat(b):
        out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def load(d0, d1):
    df = pd.concat([pd.read_parquet(REC / f"{d}.parquet") for d in days(d0, d1)], ignore_index=True)
    return df


def all_outcomes():
    mk = {}
    with open(DATA / "lighter_markets.csv") as f:
        for r in csv.DictReader(f, ["asset", "tf", "epoch", "market_id", "a", "b"]):
            if r["tf"] == str(TF):
                mk[r["market_id"]] = (r["asset"], int(r["epoch"]))
    res = {}
    closed = calendar.timegm((2026, 11, 28, 0, 0, 0))
    with open(DATA / "lighter_outcomes.csv") as f:
        for r in csv.DictReader(f, ["market_id", "status", "outcome", "local_s"]):
            if r["market_id"] in mk and r["outcome"] in ("1", "2"):
                a, e = mk[r["market_id"]]
                if e < closed or TF == 60:
                    res[(a, e)] = 1 if r["outcome"] == "2" else -1
    return res


def bias_table(df):
    """-> DataFrame (asset, epoch) -> side sign per model (+1 up, -1 down, 0 none). Inputs end at window open."""
    oc = all_outcomes()
    rows = []
    for asset, sym in (("btc", "BTCUSDT"), ("eth", "ETHUSDT")):
        k = np.load(KLINES / f"{sym}_1m.npy")
        t, h, lo, c = k["t"], k["h"], k["l"], k["c"]
        ema = np.empty(len(c))
        ema[0] = c[0]
        al = 2 / 21
        for i in range(1, len(c)):
            ema[i] = al * c[i] + (1 - al) * ema[i - 1]
        idx = {int(x): i for i, x in enumerate(t)}
        for e in np.unique(df.loc[df.asset == asset, "epoch"]):
            e = int(e)
            i = idx.get(e - 60)                         # kline closing at e
            r = {"asset": asset, "epoch": e}
            rng = np.random.default_rng([SEED, AID[asset], e])
            r["R"] = 1 if rng.integers(2) == 1 else -1
            r["S1"] = oc.get((asset, e - TF * 60), 0)
            if i is None:
                r.update(M15=0, M60=0, M240=0, EMA=0, D24=0)
            else:
                for n, name in ((15, "M15"), (60, "M60"), (240, "M240")):
                    r[name] = int(np.sign(c[i] - c[i - n])) if i - n >= 0 else 0
                r["EMA"] = int(np.sign(c[i] - ema[i]))
                r["D24"] = int(np.sign(c[i] - (h[i - 1439:i + 1].max() + lo[i - 1439:i + 1].min()) / 2)) if i >= 1439 else 0
            rows.append(r)
    return pd.DataFrame(rows)


def attach(df):
    bt = bias_table(df)
    df = df.merge(bt, on=["asset", "epoch"], how="left")
    sgn = np.where(df.side == "up", 1, -1)
    df["b_ANY"] = True
    for m in [b for b in BIASES if b != "ANY" and not b.startswith("~")]:
        df[f"b_{m}"] = df[m].values == sgn
        df[f"b_~{m}"] = df[m].values == -sgn
    return df


def masks(df):
    """Yield (cell key dict, boolean mask) over the pick-universe grid."""
    lev = {k: df.level.isin(v).values for k, v in LEVELSPECS.items()}
    tb = {k: ((df.min_left >= a) & (df.min_left < b)).values for k, (a, b) in TBS.items()}
    sg = {k: (df.spread <= v + 1e-9).values for k, v in SGS.items()}
    sc = {"btc": (df.asset == "btc").values, "eth": (df.asset == "eth").values, "pooled": np.ones(len(df), bool)}
    bi = {b: df[f"b_{b}"].values for b in BIASES}
    for lk, lm in lev.items():
        for tk, tm in tb.items():
            for gk, gm in sg.items():
                for bk, bm in bi.items():
                    m0 = lm & tm & gm & bm
                    for sk, sm in sc.items():
                        yield dict(levels=lk, time=tk, spread=gk, bias=bk, scope=sk), m0 & sm


class Boot:
    def __init__(self, epochs):
        self.ep = np.unique(epochs)
        self.n = len(self.ep)
        rng = np.random.default_rng(SEED)
        self.W = rng.multinomial(self.n, np.full(self.n, 1 / self.n), size=B).astype(np.float32)

    def vec(self, epochs, w):
        return np.bincount(np.searchsorted(self.ep, epochs), weights=w, minlength=self.n)

    def ratio_ci(self, P_, S_):
        """P_, S_: (n_epochs, k) -> 5th, 95th percentile of sum P / sum S per column (x100)."""
        num, den = self.W @ P_, self.W @ S_
        with np.errstate(invalid="ignore", divide="ignore"):
            r = num / den * 100
        return np.nanpercentile(r, 5, axis=0), np.nanpercentile(r, 95, axis=0)


def grid(df, k=P, exit_="pnl"):
    """Every pick-universe cell for one entry/exit variant."""
    bt = Boot(df.epoch.values)
    qty, pnl = df[f"{k}_qty"].values, df[f"{k}_{exit_}"].values
    filled = qty > 0
    keys, Pm, Sm, rows = [], [], [], []
    ep = df.epoch.values
    for key, m in masks(df):
        f = m & filled
        n = int(f.sum())
        sh = qty[f].sum()
        rows.append({**key, "triggers": int(m.sum()), "fills": n,
                     "net_c": pnl[f].sum() / sh * 100 if sh else np.nan,
                     "cost0_c": -(df.spread.values[f] / 2 * 100 + df[f"{k}_fee"].values[f] / np.maximum(qty[f], 1e-9) * 100).mean() if n else np.nan,
                     "days": df.day.values[f]})
        Pm.append(bt.vec(ep[f], pnl[f]))
        Sm.append(bt.vec(ep[f], qty[f]))
    lo, hi = bt.ratio_ci(np.array(Pm).T, np.array(Sm).T)
    g = pd.DataFrame(rows)
    g["lo"], g["hi"] = lo, hi
    nd = df.day.nunique()
    g["fills_day"] = g.fills / nd
    g["usd_day"] = g.net_c / 100 * 5 * g.fills / nd
    g = g.drop(columns=["days"])
    return g


def calib(df, k=P):
    """level x time x spread per scope, bias ANY; plus the < 2 min bucket."""
    bt = Boot(df.epoch.values)
    out = []
    tbs = {**TBS, f"<{MIN_LEFT} (never picked)": (0, MIN_LEFT)}
    for sc in SCOPES:
        d = df if sc == "pooled" else df[df.asset == sc]
        for L in (55, 60, 65, 70, 75, 80):
            for tk, (a, b) in tbs.items():
                for gk, gv in SGS.items():
                    m = (d.level == L) & (d.min_left >= a) & (d.min_left < b) & (d.spread <= gv + 1e-9)
                    g = d[m]
                    f = g[g[f"{k}_qty"] > 0]
                    sh = f[f"{k}_qty"].sum()
                    row = dict(scope=sc, level=L, time=tk, spread=gk, triggers=len(g), fill_rate=len(f) / max(len(g), 1))
                    if sh:
                        lo, hi = bt.ratio_ci(bt.vec(f.epoch.values, f[f"{k}_pnl"].values)[:, None], bt.vec(f.epoch.values, f[f"{k}_qty"].values)[:, None])
                        row.update(price_c=(f[f"{k}_px"] * f[f"{k}_qty"]).sum() / sh * 100, fee_c=f[f"{k}_fee"].sum() / sh * 100,
                                   win=f.win.mean(), net_c=f[f"{k}_pnl"].sum() / sh * 100, lo=lo[0], hi=hi[0], fills=len(f))
                    out.append(row)
    return pd.DataFrame(out)


def bias_vs_mirror(df, k=P):
    bt = Boot(df.epoch.values)
    out = []
    f0 = df[(df[f"{k}_qty"] > 0) & (df.min_left >= MIN_LEFT)]
    for m in [b for b in BIASES if b != "ANY" and not b.startswith("~")]:
        for lk, lv in LEVELSPECS.items():
            for sc in SCOPES:
                f = f0[f0.level.isin(lv) & ((f0.asset == sc) | (sc == "pooled"))]
                on, off = f[f[f"b_{m}"]], f[f[f"b_~{m}"]]
                if len(on) < 5 or len(off) < 5:
                    continue
                A = (bt.vec(on.epoch.values, on[f"{k}_pnl"].values), bt.vec(on.epoch.values, on[f"{k}_qty"].values))
                Z = (bt.vec(off.epoch.values, off[f"{k}_pnl"].values), bt.vec(off.epoch.values, off[f"{k}_qty"].values))
                with np.errstate(invalid="ignore", divide="ignore"):
                    d = (bt.W @ A[0]) / (bt.W @ A[1]) * 100 - (bt.W @ Z[0]) / (bt.W @ Z[1]) * 100
                pt = A[0].sum() / A[1].sum() * 100 - Z[0].sum() / Z[1].sum() * 100
                out.append(dict(bias=m, levels=lk, scope=sc, fills_on=len(on), fills_mirror=len(off),
                                net_on=A[0].sum() / A[1].sum() * 100, net_mirror=Z[0].sum() / Z[1].sum() * 100,
                                diff=pt, lo=np.nanpercentile(d, 5), hi=np.nanpercentile(d, 95),
                                side_hit=on.win.mean()))
    return pd.DataFrame(out)


def ladders(df, sel=None):
    """ANY, pooled, all[15,2), any spread unless sel given. fills/day, net, $/day at 5 and 30, hit, mean loss, worst window/day."""
    out = []
    nd = df.day.nunique()
    base = df[(df.min_left >= MIN_LEFT)] if sel is None else df[sel]
    for lk, lv in LEVELSPECS.items():
        g = base[base.level.isin(lv)]
        f = g[g[f"{P}_qty"] > 0]
        f30 = g[g["D300_l0_q30_qty"] > 0]
        sh = f[f"{P}_qty"].sum()
        w = f.groupby(["asset", "epoch"])[f"{P}_pnl"].sum()
        dd = f.groupby("day")[f"{P}_pnl"].sum()
        lose = f[f.win == 0]
        out.append(dict(levels=lk, fills=len(f), fills_day=len(f) / nd, net_c=f[f"{P}_pnl"].sum() / sh * 100,
                        usd_day_5=f[f"{P}_pnl"].sum() / nd, usd_day_30=f30["D300_l0_q30_pnl"].sum() / nd,
                        net30_c=f30["D300_l0_q30_pnl"].sum() / f30["D300_l0_q30_qty"].sum() * 100,
                        hit=f.win.mean(), mean_loss_c=(lose[f"{P}_pnl"] / lose[f"{P}_qty"]).mean() * 100,
                        worst_window_usd=w.min(), worst_day_usd=dd.min(), worst_day=dd.idxmin()))
    return pd.DataFrame(out)


def variants(df, sel):
    """Entry/exit variants for one selection (records mask)."""
    out = []
    g = df[sel]
    for k in ("D300_l0_q5", "D160_l0_q5", "D300_l1_q5", "D160_l1_q5", "D300_l0_q30", "D160_l0_q30"):
        for ex in ("pnl", "e2", "pess"):
            if ex == "e2" and f"{k}_e2" not in g:
                continue
            f = g[g[f"{k}_qty"] > 0]
            if ex == "pess":
                f = f[f[f"{k}_pess"] == 1]
            col = f"{k}_e2" if ex == "e2" else f"{k}_pnl"
            sh = f[f"{k}_qty"].sum()
            out.append(dict(entry=k, exit={"pnl": "E1", "e2": "E2 stop -15c", "pess": "E1, pessimistic fill"}[ex],
                            triggers=len(g), fills=len(f), fill_rate=len(f) / max(len(g), 1),
                            net_c=f[col].sum() / sh * 100 if sh else np.nan))
    return pd.DataFrame(out)


def maker(df):
    out = []
    for sc in SCOPES:
        for L in (55, 60, 65, 70, 75, 80):
            g = df[(df.level == L) & (df.min_left >= MIN_LEFT) & ((df.asset == sc) | (sc == "pooled"))]
            p = g[g.mk_posted == 1]
            for Q in (5, 30):
                f = p[p[f"mk_q{Q}_qty"] > 0]
                sh = f[f"mk_q{Q}_qty"].sum()
                out.append(dict(scope=sc, level=L, Q=Q, triggers=len(g), posted=len(p), fills=len(f),
                                fill_rate=len(f) / max(len(p), 1), shares=sh,
                                mo5_c=(f[f"mk_q{Q}_mo5"] * f[f"mk_q{Q}_qty"]).sum() / sh * 100 if sh else np.nan,
                                mo30_c=(f[f"mk_q{Q}_mo30"] * f[f"mk_q{Q}_qty"]).sum() / sh * 100 if sh else np.nan,
                                settle_c=f[f"mk_q{Q}_pnl"].sum() / sh * 100 if sh else np.nan))
    return pd.DataFrame(out)


def cell_mask(df, c):
    m = df.level.isin(LEVELSPECS[c["levels"]]).values.copy()
    a, b = TBS[c["time"]]
    m &= ((df.min_left >= a) & (df.min_left < b)).values
    m &= (df.spread <= SGS[c["spread"]] + 1e-9).values
    m &= df[f"b_{c['bias']}"].values
    if c["scope"] != "pooled":
        m &= (df.asset == c["scope"]).values
    return m


def cell_stats(df, c, k=P):
    m = cell_mask(df, c)
    g = df[m]
    f = g[g[f"{k}_qty"] > 0]
    bt = Boot(df.epoch.values)
    sh = f[f"{k}_qty"].sum()
    lo, hi = bt.ratio_ci(bt.vec(f.epoch.values, f[f"{k}_pnl"].values)[:, None], bt.vec(f.epoch.values, f[f"{k}_qty"].values)[:, None])
    perday = f.groupby("day").apply(lambda x: x[f"{k}_pnl"].sum() / x[f"{k}_qty"].sum() * 100, include_groups=False)
    return dict(triggers=len(g), fills=len(f), net_c=f[f"{k}_pnl"].sum() / sh * 100 if sh else np.nan,
                lo=float(lo[0]), hi=float(hi[0]), win=f.win.mean(), price_c=(f[f"{k}_px"] * f[f"{k}_qty"]).sum() / sh * 100,
                usd_total=f[f"{k}_pnl"].sum(), days_pos=int((perday > 0).sum()), days=int(df.day.nunique()),
                per_day_c=perday.round(2).to_dict())


def run_dev(a):
    out = HERE / "out" / a.tag
    out.mkdir(parents=True, exist_ok=True)
    df = attach(load(a.d0, a.d1))
    g = grid(df)
    g.to_csv(out / "grid.csv", index=False)
    calib(df).to_csv(out / "calib.csv", index=False)
    bias_vs_mirror(df).to_csv(out / "bias_mirror.csv", index=False)
    ladders(df).to_csv(out / "ladders.csv", index=False)
    maker(df).to_csv(out / "maker.csv", index=False)
    elig = g[g.fills >= 150].copy()
    se = (elig.hi - elig.lo) / 3.29
    from scipy.stats import norm
    chance = norm.sf((1.0 - elig.cost0_c) / se)
    summ = dict(cells=len(g), cells_ge150=len(elig), cells_ge150_net_ge1=int((elig.net_c >= 1).sum()),
                expected_chance_ge1=float(chance.sum()), se_median_c=float(se.median()),
                mde_median_c=float(2.5 * se.median()), mde_min_c=float(2.5 * se.min()),
                cells_ge150_lo_gt0=int((elig.lo > 0).sum()))
    best = elig.sort_values(["lo", "fills"], ascending=[False, False])
    best.head(25).to_csv(out / "top.csv", index=False)
    summ["stop_early"] = summ["cells_ge150_net_ge1"] == 0
    if len(best):
        summ["pick"] = best.iloc[0][["levels", "time", "spread", "bias", "scope"]].to_dict()
        summ["pick_stats"] = best.iloc[0][["fills", "net_c", "lo", "hi"]].astype(float).to_dict()
        sel = cell_mask(df, summ["pick"])
        variants(df, sel).to_csv(out / "pick_variants.csv", index=False)
    # variants for the broad pooled cell
    variants(df, (df.min_left >= MIN_LEFT).values).to_csv(out / "all_variants.csv", index=False)
    json.dump(summ, open(out / "summary.json", "w"), indent=1, default=str)
    print(json.dumps(summ, indent=1, default=str))


def run_hold(a):
    out = HERE / "out" / a.tag
    out.mkdir(parents=True, exist_ok=True)
    pk = json.load(open(a.pick))
    df = attach(load(a.d0, a.d1))
    c = pk["cell"]
    s = cell_stats(df, c)
    need_days = -(-5 * s["days"] // 7)   # 5 of 7 (15m holdout A); same ratio for TL1H's 21 days -> 15
    s["days_pos_needed"] = need_days
    s["rule"] = ("PASS" if s["net_c"] >= 1 and s["lo"] > 0 and s["fills"] >= 150 and s["days_pos"] >= need_days else
                 "EXTEND" if s["net_c"] >= 1 else "FAIL")
    json.dump(s, open(out / "pick_result.json", "w"), indent=1, default=str)
    variants(df, cell_mask(df, c)).to_csv(out / "pick_variants.csv", index=False)
    g = grid(df)
    g.to_csv(out / "grid.csv", index=False)
    calib(df).to_csv(out / "calib.csv", index=False)
    ladders(df).to_csv(out / "ladders.csv", index=False)
    bias_vs_mirror(df).to_csv(out / "bias_mirror.csv", index=False)
    print(json.dumps(s, indent=1, default=str))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["dev", "hold"])
    ap.add_argument("--from", dest="d0", required=True)
    ap.add_argument("--to", dest="d1", required=True)
    ap.add_argument("--pick")
    ap.add_argument("--tag")
    ap.add_argument("--records", help="records dir name under tl1/out (diagnostic)")
    ap.add_argument("--tf", type=int, default=15, choices=[15, 60])
    a = ap.parse_args()
    a.tag = a.tag or a.mode
    TF = a.tf
    if TF == 15 and date.fromisoformat(a.d1) >= date(2026, 11, 28):
        raise SystemExit("holdout B closed")
    if TF == 60:
        TBS, BIASES, MIN_LEFT = TBS_1H, BIASES_1H, 5
        KLINES = HERE / "cache" / "1h"
        REC = HERE / "out" / "records_1h"
        if date.fromisoformat(a.d1) > date(2026, 12, 20) and not (HERE.parent / "frozen" / "TL1H_pick.json").exists():
            raise SystemExit("TL1H holdout closed until frozen/TL1H_pick.json is committed")
    if a.records:
        REC = HERE / "out" / a.records
    if a.mode == "hold" and not a.pick:
        raise SystemExit("--pick required")
    (run_dev if a.mode == "dev" else run_hold)(a)
