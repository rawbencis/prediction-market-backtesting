"""B1: always buy No on above-K at 24 h (frozen/B1_plan.json). usage: b1_eval.py"""
import os, json, glob, datetime as dt, numpy as np, pandas as pd
C = 'cache/d1/c'; rows = []
for coin, sym in (('bitcoin', 'BTCUSDT'), ('ethereum', 'ETHUSDT')):
    kl = pd.read_csv(f'{C}/kl_{sym}.csv', header=None, names=['t', 'c']); kts = kl.t.values; kc = kl.c.values
    px = lambda t: kc[max(np.searchsorted(kts, t - 60, side='right') - 1, 0)]
    for f in sorted(glob.glob(f'{C}/ev_{coin}-above-on-*.json')):
        for m in json.load(open(f)):
            if not m['tok'] or not m['end'] or not m['closed']: continue
            try: op = json.loads(m['op']); y = 1 if op[0] == '1' else 0 if op[1] == '1' else None
            except Exception: y = None
            if y is None: continue
            T = int(dt.datetime.fromisoformat(m['end'].replace('Z', '+00:00')).timestamp()); pf = f"{C}/ph_{m['slug']}.json"
            if not os.path.exists(pf): continue
            ph = json.load(open(pf))
            if not ph: continue
            pt = np.array([x['t'] for x in ph]); pp = np.array([x['p'] for x in ph])
            for h in (24, 12):
                t = T - h * 3600; j = np.searchsorted(pt, t, side='right') - 1
                if j < 0 or t - pt[j] > 1200: continue
                rows.append((coin, m['end'][:10], m['slug'], h, pp[j], y, px(T) / px(t) - 1))
d = pd.DataFrame(rows, columns=['coin', 'date', 'slug', 'h', 'p', 'y', 'move']); d['ev'] = d.coin + d.date
d.to_csv('out/b1_samples.csv', index=False); rng = np.random.default_rng(1208)
def line(name, x):
    if len(x) < 5: return f'| {name} | {len(x)} | – | – | – | – | – | – |'
    paid = 1 - x.p + 0.01; net = (1 - x.y) - paid - 0.01 * paid * (1 - paid); x = x.assign(net=net)
    g = x.groupby('ev').net.agg(['sum', 'count']).values; idx = rng.integers(0, len(g), size=(2000, len(g))); bs = 100 * g[idx, 0].sum(1) / g[idx, 1].sum(1)
    lo, hi = np.percentile(bs, [5, 95]); m = 100 * net.mean(); dp = (x.groupby('ev').net.sum() > 0).mean()
    ok = m >= 1 and lo > 0 and len(x) >= 150 and dp >= .6
    return f"| {name} | {len(x)} | {m:+.2f} | [{lo:+.2f}, {hi:+.2f}] | {100*(x.y-x.p).mean():+.1f} | {(1-x.y).mean():.0%} | {dp:.0%} of {x.ev.nunique()} | {'YES' if ok else 'no'} |"
for coin, sym in (('bitcoin', 'BTCUSDT'), ('ethereum', 'ETHUSDT')):
    kl = pd.read_csv(f'{C}/kl_{sym}.csv', header=None, names=['t', 'c']); a = kl[kl.t >= 1780272000].c.iloc[0]; b = kl.c.iloc[-1]
    print(f"{coin}: {a:,.0f} on 06-01 → {b:,.0f} on 08-31 ({100*(b/a-1):+.1f}%)")
x24 = d[(d.h == 24) & (d.p >= .2) & (d.p <= .8)]
print(f"\nevents {d.ev.nunique()}, markets {d.slug.nunique()}; share of trade days on which the coin rose over the 24 h: {(x24.groupby('ev').move.first() > 0).mean():.0%}\n")
print('| set | trades | net ¢/share (No at mid + 1¢, after fee) | 90% CI (event-day bootstrap) | outcome − price of Yes (¢) | No won | event-days + | clears the bar |\n|---|---|---|---|---|---|---|---|')
print(line('**B1: 24 h, price 20–80¢ (the registered cell)**', x24))
for c in ('bitcoin', 'ethereum'): print(line(f'  {c}', x24[x24.coin == c]))
print(line('  coin rose over the 24 h', x24[x24.move > 0])); print(line('  coin fell over the 24 h', x24[x24.move <= 0]))
for lo, hi in ((.2, .4), (.4, .6), (.6, .8)): print(line(f'  price {int(lo*100)}–{int(hi*100)}¢', x24[(x24.p >= lo) & (x24.p < hi + (hi == .8) * 1e-9)]))
print(line('12 h, price 20–80¢', d[(d.h == 12) & (d.p >= .2) & (d.p <= .8)]))
for mth in ('2026-06', '2026-07', '2026-08'): print(line(f'  B1 in {mth}', x24[x24.date.str.startswith(mth)]))
