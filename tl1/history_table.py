"""Part B.3 (descriptive, selects nothing): taker buys of the favourite side on Lighter BTC/ETH 1h and 15m binaries,
by price band x time left: count, mean price, win rate, fee, net c/share (90% CI clustered by window),
with and without the top 3 taker accounts.
Sources: tl1/cache/hist/trades.jsonl (public API: 1h all; 15m epochs < 2026-11-12) and ~/lighter-data lt files
(15m 2026-11-12..11-27, recorded). Nothing at or after 2026-11-28 00:00 is read.
python3 tl1/history_table.py -> tl1/out/history/*.csv"""
import csv, json, sys
from datetime import date, timedelta
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lp_arb" / "frozen_code"))
from lighter_eval import LT_DT  # noqa: E402

DATA = Path.home() / "lighter-data"
OUT = HERE / "out" / "history"
END = 1795824000  # 2026-11-28 00:00
SPLIT = 1794441600  # 2026-11-12 00:00
BANDS = [0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.90]
TB = {15: [("pre-window", 15, 1e9), ("[15,10)", 10, 15), ("[10,5)", 5, 10), ("[5,2)", 2, 5), ("<2", -1, 2)],
      60: [("pre-window", 60, 1e9), ("[60,40)", 40, 60), ("[40,20)", 20, 40), ("[20,5)", 5, 20), ("<5", -1, 5)]}


def api():
    tr, settle = [], {}
    for line in open(HERE / "cache" / "hist" / "trades.jsonl"):
        t = json.loads(line)
        tf = 60 if t["tag"].endswith("1h") else 15
        key = (t["tag"].split("-")[0], tf, int(t["epoch"]))
        if t["type"] == "market-settlement":
            settle.setdefault(key, set()).add(float(t["price"]))
        elif t["type"] == "trade":
            tr.append(dict(asset=key[0], tf=tf, epoch=key[2], ts=t["timestamp"] / 1000, p=float(t["price"]),
                           s=float(t["size"]), up_buy=bool(t["is_maker_ask"]), ask=t["ask_account_id"], bid=t["bid_account_id"],
                           id=t["trade_id"], src="api"))
    df = pd.DataFrame(tr).drop_duplicates("id")
    bad = {k: v for k, v in settle.items() if len(v) != 1 or next(iter(v)) not in (0.0, 1.0)}
    oc = {k: next(iter(v)) == 1.0 for k, v in settle.items() if k not in bad}
    return df, oc, len(bad)


def recorded():
    mk = {}
    with open(DATA / "lighter_markets.csv") as f:
        for r in csv.DictReader(f, ["asset", "tf", "epoch", "market_id", "a", "b"]):
            if r["tf"] == "15":
                mk[r["market_id"]] = (r["asset"], 15, int(r["epoch"]))
    oc = {}
    with open(DATA / "lighter_outcomes.csv") as f:
        for r in csv.DictReader(f, ["market_id", "status", "outcome", "local_s"]):
            if r["market_id"] in mk and r["outcome"] in ("1", "2") and mk[r["market_id"]][2] < END:
                oc[mk[r["market_id"]]] = r["outcome"] == "2"
    parts = []
    d = date(2026, 11, 11)
    while d <= date(2026, 11, 27):
        for h in range(24):
            p = DATA / d.isoformat() / f"lt-{h:02d}.bin"
            if p.exists():
                T = np.fromfile(p, LT_DT)
                T = T[(T["tf"] == 15) & (T["e"] >= SPLIT) & (T["e"] < END)]
                parts.append(pd.DataFrame(dict(asset=np.where(T["a"] == 0, "btc", "eth"), tf=15, epoch=T["e"].astype(np.int64),
                                               ts=T["T"] / 1000, p=T["p"] / 1e4, s=T["s"].astype(float), up_buy=T["buy"] == 1,
                                               ask=T["aa"], bid=T["ba"], id=T["id"], src="rec")))
        d += timedelta(days=1)
    return pd.concat(parts, ignore_index=True).drop_duplicates("id"), oc


def boot(g, B=2000, seed=20261130):
    x = g.groupby("win_key")[["pnl", "s"]].sum().values
    if len(x) < 5:
        return np.nan, np.nan
    rng = np.random.default_rng(seed)
    w = rng.multinomial(len(x), np.full(len(x), 1 / len(x)), size=B)
    r = (w @ x[:, 0]) / (w @ x[:, 1]) * 100
    return np.percentile(r, 5), np.percentile(r, 95)


def table(df, label):
    out = []
    for tf in (60, 15):
        d0 = df[df.tf == tf]
        for nm, lo, hi in TB[tf]:
            d1 = d0[(d0.min_left > lo) & (d0.min_left <= hi)] if nm != "pre-window" else d0[d0.min_left > lo]
            for i in range(len(BANDS) - 1):
                g = d1[(d1.q >= BANDS[i]) & (d1.q < BANDS[i + 1])]
                if not len(g):
                    continue
                sh = g.s.sum()
                l_, h_ = boot(g)
                out.append(dict(set=label, tf=f"{tf}m" if tf == 15 else "1h", time=nm, band=f"{BANDS[i]*100:.0f}-{BANDS[i+1]*100:.0f}",
                                trades=len(g), windows=g.win_key.nunique(), shares=sh, mean_px_c=(g.q * g.s).sum() / sh * 100,
                                win=(g.win * g.s).sum() / sh, fee_c=(g.fee * g.s).sum() / sh * 100, net_c=g.pnl.sum() / sh * 100, lo=l_, hi=h_))
    return pd.DataFrame(out)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    a, oc_a, bad = api()
    r, oc_r = recorded()
    # overlap check: 15m windows on 11-11 in both sources
    ov = {}
    rr = r  # recorded rows here are epochs >= 11-12 only; the overlap check uses the raw lt for 11-11
    T = []
    for h in range(24):
        p = DATA / "2026-11-11" / f"lt-{h:02d}.bin"
        if p.exists():
            x = np.fromfile(p, LT_DT)
            T.append(x[x["tf"] == 15])
    T = np.concatenate(T)
    rec_ids = set(T["id"].tolist())
    a11 = a[(a.tf == 15) & (a.epoch >= SPLIT - 86400) & (a.epoch < SPLIT) & a.epoch.isin(np.unique(T["e"]).astype(np.int64))]
    ov = dict(api_trades_in_recorded_windows=len(a11), of_which_in_recorder=int(a11.id.isin(rec_ids).sum()),
              recorder_trades_those_windows=int(len(np.unique(T["id"][np.isin(T["e"], a11.epoch.unique())]))))
    oc = {**oc_a, **oc_r}
    agree = [oc_a[k] == oc_r[k] for k in oc_a if k in oc_r]
    df = pd.concat([a[~((a.tf == 15) & (a.epoch >= SPLIT))], r], ignore_index=True)
    df = df[df.epoch < END]
    df["won_up"] = [oc.get((x, t, e)) for x, t, e in zip(df.asset, df.tf, df.epoch)]
    n_no = int(df.won_up.isna().sum())
    df = df[df.won_up.notna()].copy()
    df["q"] = np.where(df.up_buy, df.p, 1 - df.p)                   # price of the side the taker bought
    df["win"] = np.where(df.up_buy, df.won_up, ~df.won_up.astype(bool)).astype(float)
    df["fee"] = 0.01 * df.q * (1 - df.q)
    df["pnl"] = (df.win - df.q - df.fee) * df.s
    df["taker"] = np.where(df.up_buy, df.bid, df.ask)
    df["min_left"] = (df.epoch + df.tf * 60 - df.ts) / 60
    df["win_key"] = df.tf.astype(str) + "-" + df.epoch.astype(str)   # BTC and ETH of one window together
    fav = df[df.q >= 0.55]
    top = {tf: df[df.tf == tf].groupby("taker").s.sum().nlargest(3) for tf in (15, 60)}
    no_top = fav[~np.array([t in top[tf].index for t, tf in zip(fav.taker, fav.tf)], dtype=bool)]
    t1 = pd.concat([table(fav, "all takers"), table(no_top, "without top-3 takers")], ignore_index=True)
    t1.to_csv(OUT / "favourite_taker_buys.csv", index=False)
    summ = dict(api_trades=len(a), recorded_trades=len(r), markets_bad_settlement=bad, trades_without_outcome=n_no,
                outcome_agreement_api_vs_recorder=f"{sum(agree)}/{len(agree)}", overlap_11_11=ov,
                first_1h=str(pd.to_datetime(df[df.tf == 60].epoch.min(), unit="s")), first_15m=str(pd.to_datetime(df[df.tf == 15].epoch.min(), unit="s")),
                per_tf={f"{tf}": dict(trades=int((df.tf == tf).sum()), windows=int(df[df.tf == tf].win_key.nunique()),
                                      taker_usd=float((df[df.tf == tf].p * df[df.tf == tf].s).sum()),
                                      days=float((df[df.tf == tf].epoch.max() - df[df.tf == tf].epoch.min()) / 86400 + 1))
                        for tf in (15, 60)},
                top3={f"{tf}": {str(k): float(v) for k, v in top[tf].items()} for tf in (15, 60)},
                top3_share={f"{tf}": float(top[tf].sum() / df[df.tf == tf].s.sum()) for tf in (15, 60)},
                fav_pooled={f"{tf}": dict(trades=int((fav.tf == tf).sum()), net_c=float(fav[fav.tf == tf].pnl.sum() / fav[fav.tf == tf].s.sum() * 100),
                                          ci=[float(x) for x in boot(fav[fav.tf == tf])]) for tf in (15, 60)},
                fav_pooled_no_top={f"{tf}": dict(trades=int((no_top.tf == tf).sum()), net_c=float(no_top[no_top.tf == tf].pnl.sum() / no_top[no_top.tf == tf].s.sum() * 100),
                                                 ci=[float(x) for x in boot(no_top[no_top.tf == tf])]) for tf in (15, 60)})
    # pooled over the minutes a TL1/TL1H trigger can use (15m [15,2), 1h [60,5)) vs the last minutes
    rng_ = {15: [("in-window [15,2)", 2, 15), ("<2", -1, 2)], 60: [("in-window [60,5)", 5, 60), ("<5", -1, 5)]}
    summ["fav_pooled_by_time"] = {f"{lab} {tf}": {nm: dict(trades=int(len(g)), windows=int(g.win_key.nunique()), net_c=float(g.pnl.sum() / g.s.sum() * 100),
                                                          ci=[float(x) for x in boot(g)])
                                                      for nm, lo, hi in rng_[tf]
                                                      for g in [d_[(d_.tf == tf) & (d_.min_left > lo) & (d_.min_left <= hi)]]}
                                  for lab, d_ in (("all", fav), ("no_top3", no_top)) for tf in (15, 60)}
    json.dump(summ, open(OUT / "summary.json", "w"), indent=1, default=str)
    print(json.dumps(summ, indent=1, default=str))


if __name__ == "__main__":
    main()
