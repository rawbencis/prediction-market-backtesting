"""Fetch trades of leaderboard wallets (public Data API v2, cached, <= 2 req/s). usage: lb_fetch.py N_WALLETS MAX_PAGES"""
import json, os, sys, time, urllib.request
N, MAXP = int(sys.argv[1]), int(sys.argv[2])
T0, T1 = 1794614400, 1796688000   # 2026-11-14 .. 2026-12-08
os.makedirs('cache/lb/trades', exist_ok=True)
lb = json.load(open('cache/lb/crypto_month.json'))['data']
ws = [r for r in lb if r['volume'] >= 50000][:N]
def get(url):
    for k in range(4):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'research-client'})
            j = json.load(urllib.request.urlopen(req, timeout=40)); time.sleep(0.55); return j
        except Exception as e:
            print('err', repr(e)[:100], flush=True); time.sleep(3 * (k + 1))
    return None
for r in ws:
    w = r['user_id']; f = f'cache/lb/trades/{w}.json'
    if os.path.exists(f): continue
    rows, cur = [], None
    for p in range(MAXP):
        u = f'https://data-api.polymarket.com/v2/trades?user={w}&start={T0}&end={T1}&limit=1000&taker_only=false' + (f'&cursor={cur}' if cur else '')
        j = get(u)
        if not j or not j.get('data'): break
        rows += [(x['timestamp'], x['side'], x['price'], x['size'], x['slug'], x['outcome'], x['condition_id']) for x in j['data']]
        pg = j.get('pagination') or {}
        if not pg.get('has_more'): break
        cur = pg.get('next_cursor')
    json.dump(dict(wallet=w, name=r['user_name'], lb_pnl=r['pnl'], lb_volume=r['volume'], rank=r['rank'], capped=len(rows) >= MAXP * 1000, trades=rows), open(f, 'w'))
    print(r['rank'], w[:10], len(rows), flush=True)
print('done', flush=True)
