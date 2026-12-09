"""DT1b: the registered one-trade-per-market rule on Sep-Oct (frozen/DT1b_plan.json). usage: dt1b_eval.py build | read"""
import os, sys, numpy as np, pandas as pd
os.environ['DT1_SYNC'] = '1'
sys.path.insert(0, 'd'); import dt1_eval as D
OUT = 'out/dt1b_samples.csv'
if sys.argv[1] == 'build':
    D.build(sfx='_b', evdir='cache/d1/b', out=OUT); sys.exit()
d = pd.read_csv(OUT); d['ev'] = d.coin + d.date; rng = np.random.default_rng(1208)
print(f"samples {len(d)}, event-days {d.ev.nunique()}, markets {d.slug.nunique()}, dates {d.date.min()}..{d.date.max()}; BTC spot first/last sample {d[d.coin=='bitcoin'].sort_values('date').S.iloc[0]:,.0f} / {d[d.coin=='bitcoin'].sort_values('date').S.iloc[-1]:,.0f}")
print('\n| strike kind | samples | outcome − price (¢) | model − price (¢) |\n|---|---|---|---|')
for k, g in d.groupby('kind'): print(f"| {k} | {len(g)} | {100*(g.y-g.p_pm).mean():+.1f} | {100*(g.p_model-g.p_pm).mean():+.1f} |")
b = np.array([0.135, 0.924, 1.452]); X = np.column_stack([np.ones(len(d)), D.logit(d.p_pm.values), D.logit(d.p_model.values) - D.logit(d.p_pm.values)])
d['q'] = 1 / (1 + np.exp(-X @ b)); d['dl'] = D.ll(d.q.values, d.y.values) - D.ll(d.p_pm.values, d.y.values); d['dm'] = D.ll(d.p_model.values, d.y.values) - D.ll(d.p_pm.values, d.y.values)
def ci(col):
    g = d.groupby('ev')[col].agg(['sum', 'count']).values; idx = rng.integers(0, len(g), size=(2000, len(g))); bs = g[idx, 0].sum(1) / g[idx, 1].sum(1); return np.percentile(bs, [5, 95])
lo, hi = ci('dl'); lo2, hi2 = ci('dm')
print(f"\nForecast, coefficients from the November dev set: blend − market log-loss {d.dl.mean():+.4f} [{lo:+.4f}, {hi:+.4f}]; model alone − market {d.dm.mean():+.4f} [{lo2:+.4f}, {hi2:+.4f}]")
print('\n| threshold | trades | net ¢/share | 90% CI (event-day bootstrap) | win | mean paid | event-days + | clears the bar |\n|---|---|---|---|---|---|---|---|')
keep = {}
for th in (0.05, 0.03):
    x = d[np.abs(d.p_model - d.p_pm) >= th].sort_values('h', ascending=False).groupby('slug').head(1).copy()
    yes = x.p_model > x.p_pm; paid = np.where(yes, x.p_pm, 1 - x.p_pm) + 0.01; w = np.where(yes, x.y, 1 - x.y)
    x['net'] = w - paid - 0.01 * paid * (1 - paid); x['yes'] = yes; x['w'] = w; x['paid'] = paid; keep[th] = x
    g = x.groupby('ev').net.agg(['sum', 'count']).values; idx = rng.integers(0, len(g), size=(2000, len(g))); bs = g[idx, 0].sum(1) / g[idx, 1].sum(1) * 100
    lo, hi = np.percentile(bs, [5, 95]); m = 100 * x.net.mean(); dp = (x.groupby('ev').net.sum() > 0).mean()
    ok = m >= 1 and lo > 0 and len(x) >= 150 and dp >= .6
    print(f"| {th} {'(the registered cell)' if th == 0.05 else '(beside it)'} | {len(x)} | {m:+.2f} | [{lo:+.2f}, {hi:+.2f}] | {w.mean():.0%} | {paid.mean():.2f} | {dp:.0%} of {x.ev.nunique()} | {'YES' if ok else 'no'} |")
print('\n| threshold | strike kind | side bought | trades | net ¢/share | win | mean paid |\n|---|---|---|---|---|---|---|')
for th, x in keep.items():
    for (k, y), g in x.groupby(['kind', 'yes']): print(f"| {th} | {k} | {'Yes' if y else 'No'} | {len(g)} | {100*g.net.mean():+.1f} | {g.w.mean():.0%} | {g.paid.mean():.2f} |")
