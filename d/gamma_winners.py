"""Fetch winners for recorded up/down markets from Gamma (public), cached. <= 2 req/s.
usage: gamma_winners.py EPOCH_LO EPOCH_HI  -> cache/gamma/winners.csv (slug,winner,volume)"""
import sys, os, json, time, csv, urllib.request, urllib.parse
lo, hi = int(sys.argv[1]), int(sys.argv[2])
os.makedirs('cache/gamma', exist_ok=True)
OUT = 'cache/gamma/winners.csv'
done = set()
if os.path.exists(OUT):
    done = {r[0] for r in csv.reader(open(OUT))}
slugs = []
for r in csv.reader(open(os.path.expanduser('~/shadow-rec/markets.csv'))):
    try:
        tf, ep = int(r[0]), int(r[1])
    except ValueError:
        continue
    if lo <= ep < hi and r[3] not in done:
        slugs.append(r[3])
slugs = sorted(set(slugs))
print('to fetch', len(slugs), flush=True)
B = 40
with open(OUT, 'a') as fh:
    for i in range(0, len(slugs), B):
        q = '&'.join('slug=' + s for s in slugs[i:i + B])
        url = f'https://gamma-api.polymarket.com/markets?{q}&closed=true&limit={B}'
        for attempt in range(4):
            try:
                req = urllib.request.Request(url, headers={'User-Agent': 'research-client'})
                js = json.load(urllib.request.urlopen(req, timeout=30)); break
            except Exception as e:
                print('err', i, repr(e)[:100], flush=True); time.sleep(5 * (attempt + 1)); js = None
        if js is None: continue
        for m in js:
            try:
                op = json.loads(m.get('outcomePrices') or '[]')
                w = 'UP' if op[0] == '1' else 'DOWN' if op[1] == '1' else ''
            except Exception:
                w = ''
            fh.write(f"{m['slug']},{w},{float(m.get('volume') or 0):.0f}\n")
        fh.flush()
        if i % 2000 == 0: print(i, len(js), flush=True)
        time.sleep(0.55)
print('done', flush=True)
