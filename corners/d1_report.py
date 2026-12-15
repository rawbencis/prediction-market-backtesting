"""D1 report (frozen/D1_plan.json) from cache/d1/gap.csv."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nex.c1_report import boot  # noqa: E402


def main(path="cache/d1/gap.csv"):
    x = pd.read_csv(path)
    x["mid"] = (x.bid + x.ask) / 2
    x["gap"] = x[["g_yes", "g_no"]].max(axis=1)
    x["side"] = np.where(x.g_yes >= x.g_no, "yes", "no")
    x["out_band"] = np.where(x.side == "yes", x.p_lo - x.ask - x.rate * x.ask * (1 - x.ask), x.bid - x.p_hi - x.rate * x.bid * (1 - x.bid)) > 0.03
    x["sz"] = np.where(x.side == "yes", x.ask_sz, x.bid_sz)
    x["usd"] = np.where(x.side == "yes", x.usd_yes, x.usd_no)
    x["bucket"] = pd.cut(x.hours, [0, 8, 32, 24 * 9], labels=["< 8 h", "8-32 h", "32 h - 9 d"]).astype(str)
    x["live"] = (x.mid >= 0.03) & (x.mid <= 0.97)
    ts = np.sort(x.t.unique())
    print(f"samples {len(ts)}, {pd.to_datetime(ts[0], unit='s'):%H:%M}-{pd.to_datetime(ts[-1], unit='s'):%H:%M} UTC; market-samples {len(x)} ({x.live.sum()} with the mid within 3-97c); markets {x.slug.nunique()}")
    print("\n| asset | kind | to resolution | beyond the last Deribit expiry | market-samples (mid 3-97c) | spread c (median) | median abs(model - mid) c | model band half-width c | gap > 0 | > 1c | > 3c | > 3c and outside the band | shares at the price (median, gap > 3c) | $ available at gap > 0 (median, gap > 3c) |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for (a, k, b, by), g in x[x.live].groupby(["asset", "kind", "bucket", "beyond"]):
        big = g[g.gap > 0.03]
        print(f"| {a} | {k} | {b} | {'yes' if by else 'no'} | {len(g)} | {(g.ask - g.bid).median() * 100:.1f} | {(g.p - g.mid).abs().median() * 100:.2f} | {((g.p_hi - g.p_lo) / 2).median() * 100:.2f} | {(g.gap > 0).mean():.0%} | "
              f"{(g.gap > 0.01).mean():.0%} | {(g.gap > 0.03).mean():.1%} | {((g.gap > 0.03) & g.out_band).mean():.1%} | {big.sz.median() if len(big) else float('nan'):.0f} | {big.usd.median() if len(big) else float('nan'):.0f} |")  # fmt: skip
    # episodes of gap > 3c per market and side on the 5 min grid
    step = 300
    eps = []
    for (slug, side), g in x[x.live].sort_values("t").groupby(["slug", "side"]):
        g = g.reset_index(drop=True)
        hit = (g.gap > 0.03).values
        t = g.t.values
        i = 0
        while i < len(g):
            if hit[i] and (i == 0 or not hit[i - 1] or t[i] - t[i - 1] > 1.6 * step):
                j = i
                while j + 1 < len(g) and hit[j + 1] and t[j + 1] - t[j] <= 1.6 * step:
                    j += 1
                eps.append(dict(slug=slug, side=side, i0=g.index[i], t0=t[i], dur=(t[j] - t[i]) / 60 + 5, censored=j == len(g) - 1, row=g.iloc[i]))
                i = j + 1
            else:
                i += 1
    print(f"\nepisodes of gap > 3c after the fee: {len(eps)} on {len({e['slug'] for e in eps})} markets")
    if not eps:
        return
    E = pd.DataFrame([{**{k: v for k, v in e.items() if k != 'row'}, **e["row"].to_dict()} for e in eps])
    print(f"duration, minutes (5 min grid): median {E.dur.median():.0f}, p25 {E.dur.quantile(0.25):.0f}, p75 {E.dur.quantile(0.75):.0f}, p90 {E.dur.quantile(0.9):.0f}; still open at the last sample {E.censored.mean():.0%}")
    print(f"outside the model band at the start: {E.out_band.mean():.0%}; with >= $200 at gap > 0: {(E.usd >= 200).mean():.0%}; both, distinct markets: {E[E.out_band & (E.usd >= 200)].slug.nunique()}")
    key = x.set_index(["slug", "t"])
    print("\n| after the episode start | n | Polymarket mid moved towards the model c | model moved towards the mid c | share of the closing done by Polymarket | paper value at the real ask against the later mid c [90%] |")
    print("|---|---|---|---|---|---|")
    tsa = np.sort(x.t.unique())
    for h in (30, 60, 120):
        rows = []
        for e in E.itertuples():
            j = np.searchsorted(tsa, e.t0 + h * 60 - 100)
            if j >= len(tsa) or abs(tsa[j] - (e.t0 + h * 60)) > 200 or (e.slug, tsa[j]) not in key.index:
                continue
            r = key.loc[(e.slug, tsa[j])]
            sg = 1.0 if e.side == "yes" else -1.0
            dm, dp = (r.mid - e.mid) * sg * 100, -(r.p - e.p) * sg * 100
            cost = (e.ask + e.rate * e.ask * (1 - e.ask)) if e.side == "yes" else ((1 - e.bid) + e.rate * e.bid * (1 - e.bid))
            val = ((r.mid if e.side == "yes" else 1 - r.mid) - cost) * 100
            rows.append((dm, dp, val, e.t0, e.out_band and e.usd >= 200))
        if not rows:
            continue
        r = np.array(rows, dtype=float)
        for name, m in (("all", np.ones(len(r), bool)), ("outside the band and >= $200", r[:, 4] > 0)):
            q = r[m]
            if len(q) < 3:
                continue
            lo, hi = boot(q[:, 2], q[:, 3])
            tot = q[:, 0].mean() + q[:, 1].mean()
            print(f"| +{h} min, {name} | {len(q)} | {q[:, 0].mean():+.2f} | {q[:, 1].mean():+.2f} | {q[:, 0].mean() / tot if abs(tot) > 1e-9 else float('nan'):.0%} | {q[:, 2].mean():+.2f} [{lo:+.2f}, {hi:+.2f}] |")
    b = x.drop_duplicates(["t", "asset"])
    for a, g in b.groupby("asset"):
        bp = (g.spot / g["index"] - 1) * 1e4
        print(f"\n{a}: Binance spot against the Deribit index, bp: mean {bp.mean():+.1f}, sd {bp.std():.1f}, min {bp.min():+.1f}, max {bp.max():+.1f} ({len(g)} samples)")

        # what the basis is worth: probability per bp of the settlement price at the strike pair around spot ('above' markets)
        ab = x[(x.asset == a) & (x.kind == "above")]
        rows = []
        for (t, ev), q in ab.groupby(["t", "event"]):
            q = q.sort_values("lo")
            j = np.searchsorted(q.lo.values, q.spot.iloc[0])
            if 0 < j < len(q):
                lo_, hi_ = q.iloc[j - 1], q.iloc[j]
                rows.append((lo_.hours, (lo_.p - hi_.p) / (np.log(hi_.lo / lo_.lo) * 1e4) * 100))
        if rows:
            r = pd.DataFrame(rows, columns=["h", "c_bp"])
            parts = []
            for lab, lo_h, hi_h in (("< 3 h", 0, 3), ("3-8 h", 3, 8), ("8-32 h", 8, 32), ("32-56 h", 32, 56), ("> 56 h", 56, 999)):
                q = r[(r.h >= lo_h) & (r.h < hi_h)]
                if len(q):
                    parts.append(f"{lab}: {q.c_bp.median():.2f} c per bp, so the mean basis is worth {q.c_bp.median() * abs(bp.mean()):.1f} c and 1 sd of it {q.c_bp.median() * bp.std():.2f} c")
            print(f"{a}: model probability per bp of settlement price between the two strikes around spot, by time to resolution: " + "; ".join(parts))
    settle(x, E)


def settle(x, E, T=1797354000):
    """Events resolving at 17:00 UTC today: value at settlement of entering at each episode start, and of every gap > 3c market-sample.
    Outcome from the Binance spot 1 m candle that opens at 17:00:00 UTC (12:00 ET), its close; public klines."""
    import time

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import net

    if time.time() < T + 120:
        print("\nsettlement: the 17:00 UTC candle has not closed yet")
        return
    close = {}
    for a, sym in (("BTC", "BTCUSDT"), ("ETH", "ETHUSDT")):
        k = net.getj(f"https://api.binance.com/api/v3/klines?symbol={sym}&interval=1m&startTime={T * 1000}&limit=1")
        close[a] = float(k[0][4])
    print(f"\nSettlement of the events resolving today 17:00 UTC (Binance 1 m candle opening 17:00:00, close: BTC {close['BTC']:.2f}, ETH {close['ETH']:.2f}); by my own reading of the candle, not Gamma's resolution")

    def val(r):
        c = close[r.asset]
        yes = (c >= r.lo) and (c < r.hi) if r.kind == "range" else c > r.lo
        if r.side == "yes":
            return (float(yes) - r.ask - r.rate * r.ask * (1 - r.ask)) * 100
        return (float(not yes) - (1 - r.bid) - r.rate * r.bid * (1 - r.bid)) * 100

    print("| set | n | distinct markets | events | value at settlement c | value against the mid 60 min later is in the table above | near the strike (settle within 10 bp of a boundary) |")
    print("|---|---|---|---|---|---|---|")
    for name, q in (("episode starts, gap > 3c", E[E["T"] == T] if len(E) else E), ("episode starts, outside the band and >= $200", E[(E["T"] == T) & E.out_band & (E.usd >= 200)] if len(E) else E),
                    ("every market-sample with gap > 3c", x[(x["T"] == T) & (x.gap > 0.03)]), ("every market-sample with gap > 1c", x[(x["T"] == T) & (x.gap > 0.01)]),
                    ("every live market-sample, the side the model favours (no gap filter)", x[(x["T"] == T) & x.live])):  # fmt: skip
        if not len(q):
            print(f"| {name} | 0 | | | | | |")
            continue
        v = np.array([val(r) for r in q.itertuples()])
        near = np.array([min(abs(np.log(close[r.asset] / b)) for b in (r.lo, r.hi) if np.isfinite(b) and b > 0) < 1e-3 for r in q.itertuples()])
        byev = pd.Series(v).groupby([q.asset.values, q.kind.values]).mean()
        print(f"| {name} | {len(q)} | {q.slug.nunique()} | {q.event.nunique()} | {v.mean():+.2f} (by event: {', '.join(f'{k[0]} {k[1]} {m:+.1f}' for k, m in byev.items())}) | | {near.mean():.0%} |")
    print("Four events (BTC / ETH x above / range) on one settlement price each: this is four draws, two per asset on the same price, not a sample.")


if __name__ == "__main__":
    main(*sys.argv[1:])
