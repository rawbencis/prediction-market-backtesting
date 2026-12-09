"""DV1b: the registered one-trade-per-market rule on Sep-Oct above-K markets (frozen/DV1b_plan.json). usage: dv1b_eval.py"""
import os, json, glob, math, datetime as dt, numpy as np, pandas as pd
C = 'cache/d1'; B = 'cache/d1/b'; HS = [24, 12, 6, 3, 1]; YR = 365.0 * 86400
MON = {m: i + 1 for i, m in enumerate(['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'])}
N = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))
rows = []
for coin, cur, sym in (('bitcoin', 'BTC', 'BTCUSDT'), ('ethereum', 'ETH', 'ETHUSDT')):
    kl = pd.read_csv(f'{C}/klhl_{sym}_b.csv', header=None, names=['t', 'h', 'l', 'c']); kts = kl.t.values; kc = kl.c.values
    db = pd.read_csv(f'{C}/dbt_{cur}_b.csv', header=None, names=['ts', 'inst', 'iv', 'idx', 'px', 'amt'])
    sp = db.inst.str.split('-', expand=True)
    emap = {s: int(dt.datetime(2000 + int(s[-2:]), MON[s[-5:-2]], int(s[:-5]), 8, tzinfo=dt.timezone.utc).timestamp()) for s in sp[1].unique()}
    db['E'] = sp[1].map(emap); db['K'] = sp[2].astype(float); db['t'] = db.ts // 1000
    db = db[(db.iv > 5) & (db.iv < 400)].sort_values('t'); dts = db.t.values
    for f in sorted(glob.glob(f'{B}/ev_{coin}-above-on-*.json')):
        for m in json.load(open(f)):
            if not m['tok'] or not m['end'] or not m['closed']: continue
            try: op = json.loads(m['op']); y = 1 if op[0] == '1' else 0 if op[1] == '1' else None
            except Exception: y = None
            if y is None: continue
            K = float(str(m['K']).replace(',', '').replace('$', '')); T = int(dt.datetime.fromisoformat(m['end'].replace('Z', '+00:00')).timestamp())
            pf = f"{B}/ph_{m['slug']}.json"
            if not os.path.exists(pf): continue
            ph = json.load(open(pf))
            if not ph: continue
            pt = np.array([x['t'] for x in ph]); pp = np.array([x['p'] for x in ph])
            for h in HS:
                t = T - h * 3600; j = np.searchsorted(pt, t, side='right') - 1
                if j < 0 or t - pt[j] > 1200: continue
                p_pm = pp[j]
                if not (0.05 <= p_pm <= 0.95): continue
                t = int(pt[j])                                    # synchronised: model at the price point's time
                k = np.searchsorted(kts, t - 60, side='right') - 1
                if k < 0 or t - 60 - kts[k] > 300: continue
                S = kc[k]
                lo, hi = np.searchsorted(dts, t - 6 * 3600), np.searchsorted(dts, t, side='right')
                x = db.iloc[lo:hi]; x = x[x.E > t]
                if not len(x): continue
                w = np.exp(-np.abs(np.log(x.K.values / K)) / 0.01) * np.exp(-(t - x.t.values) / 7200.0)
                x = x.assign(w=w, wiv=w * x.iv.values / 100)
                g = x.groupby('E').agg(n=('w', 'size'), w=('w', 'sum'), wiv=('wiv', 'sum')); g = g[(g.n >= 3) & (g.w > 1e-12)]
                if not len(g): continue
                g['sig'] = g.wiv / g.w; e1 = g[g.index <= T]; e2 = g[g.index >= T]
                if len(e1) and len(e2):
                    E1, s1 = e1.index[-1], e1.sig.iloc[-1]; E2, s2 = e2.index[0], e2.sig.iloc[0]
                    w1 = s1 * s1 * (E1 - t) / YR; w2 = s2 * s2 * (E2 - t) / YR
                    v = w1 + (w2 - w1) * (T - E1) / (E2 - E1) if E2 > E1 else w2
                elif len(e2): v = e2.sig.iloc[0] ** 2 * (T - t) / YR
                else: v = e1.sig.iloc[-1] ** 2 * (T - t) / YR
                if not v > 0: continue
                rows.append((coin, m['end'][:10], m['slug'], K, h, p_pm, S, N((math.log(S / K) - 0.5 * v) / math.sqrt(v)), y))
d = pd.DataFrame(rows, columns=['coin', 'date', 'slug', 'K', 'h', 'p_pm', 'S', 'p_model', 'y']); d['ev'] = d.coin + d.date
d.to_csv('out/dv1b_samples.csv', index=False); rng = np.random.default_rng(1208)
ll = lambda p, y: -(y * np.log(np.clip(p, 1e-4, 1 - 1e-4)) + (1 - y) * np.log(1 - np.clip(p, 1e-4, 1 - 1e-4)))
paidn = 1 - d.p_pm + 0.01
print(f"samples {len(d)}, event-days {d.ev.nunique()}, markets {d.slug.nunique()}, dates {d.date.min()}..{d.date.max()}; outcome − price {100*(d.y-d.p_pm).mean():+.1f}¢; model − price {100*(d.p_model-d.p_pm).mean():+.1f}¢; always buy No {100*((1-d.y)-paidn-0.01*paidn*(1-paidn)).mean():+.2f}¢/share")
d['dm'] = ll(d.p_model.values, d.y.values) - ll(d.p_pm.values, d.y.values); g = d.groupby('ev').dm.agg(['sum', 'count']).values; idx = rng.integers(0, len(g), size=(2000, len(g))); bs = g[idx, 0].sum(1) / g[idx, 1].sum(1)
print(f"model alone − market log-loss {d.dm.mean():+.4f} [{np.percentile(bs,5):+.4f}, {np.percentile(bs,95):+.4f}]")
print('\n| threshold | trades | net ¢/share | 90% CI (event-day bootstrap) | win | mean paid | event-days + | Yes buys: n, ¢ | No buys: n, ¢ | clears the bar |\n|---|---|---|---|---|---|---|---|---|---|')
for th in (0.05, 0.03):
    x = d[np.abs(d.p_model - d.p_pm) >= th].sort_values('h', ascending=False).groupby('slug').head(1).copy()
    yes = x.p_model > x.p_pm; paid = np.where(yes, x.p_pm, 1 - x.p_pm) + 0.01; w = np.where(yes, x.y, 1 - x.y); x['net'] = w - paid - 0.01 * paid * (1 - paid)
    g = x.groupby('ev').net.agg(['sum', 'count']).values; idx = rng.integers(0, len(g), size=(2000, len(g))); bs = g[idx, 0].sum(1) / g[idx, 1].sum(1) * 100
    lo, hi = np.percentile(bs, [5, 95]); m = 100 * x.net.mean(); dp = (x.groupby('ev').net.sum() > 0).mean(); ok = m >= 1 and lo > 0 and len(x) >= 150 and dp >= .6
    f = lambda z: f"{len(z)}, {100*z.net.mean():+.1f}" if len(z) else '0, –'
    print(f"| {th} {'(the registered cell)' if th == 0.05 else '(beside it)'} | {len(x)} | {m:+.2f} | [{lo:+.2f}, {hi:+.2f}] | {w.mean():.0%} | {paid.mean():.2f} | {dp:.0%} of {x.ev.nunique()} | {f(x[yes])} | {f(x[~yes])} | {'YES' if ok else 'no'} |")
