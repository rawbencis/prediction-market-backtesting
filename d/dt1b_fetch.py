import json, os, time, gzip, datetime as dt, urllib.request
C = 'cache/d1'
def get(url):
    for k in range(4):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'research-client', 'Accept-Encoding': 'gzip'})
            raw = urllib.request.urlopen(req, timeout=40).read()
            try: raw = gzip.decompress(raw)
            except Exception: pass
            time.sleep(0.55); return json.loads(raw)
        except Exception as e:
            print('err', url[:90], repr(e)[:100], flush=True); time.sleep(3 * (k + 1))
    return None
days = [dt.date(2026, 9, 1) + dt.timedelta(d) for d in range(61)]
T0, T1 = 1788134400000, 1793520000000   # 2026-08-31 00:00 .. 2026-11-01 08:00 UTC
for cur in ('BTC', 'ETH'):                # slowest first, different host from the others
    f = f'{C}/dbt_{cur}_b.csv'
    if os.path.exists(f): continue
    out = []; t = T0
    while t < T1:
        j = get(f'https://history.deribit.com/api/v2/public/get_last_trades_by_currency_and_time?currency={cur}&kind=option&start_timestamp={t}&end_timestamp={T1}&count=1000&sorting=asc')
        if not j or 'result' not in j: break
        tr = j['result']['trades']
        if not tr: break
        out += [(x['timestamp'], x['instrument_name'], x['iv'], x['index_price'], x['price'], x['amount']) for x in tr]
        if not j['result'].get('has_more'): break
        t = tr[-1]['timestamp'] + 1
    open(f, 'w').write(''.join(','.join(map(str, r)) + '\n' for r in out)); print(f, len(out), flush=True)
for sym in ('BTCUSDT', 'ETHUSDT'):
    f = f'{C}/klhl_{sym}_b.csv'
    if os.path.exists(f): continue
    rows = []; t = T0
    while t < T1:
        j = get(f'https://api.binance.com/api/v3/klines?symbol={sym}&interval=1m&startTime={t}&limit=1000')
        if not j: break
        rows += [(k[0] // 1000, k[2], k[3], k[4]) for k in j]; t = j[-1][0] + 60000
    open(f, 'w').write(''.join(f'{a},{b},{c},{d}\n' for a, b, c, d in rows)); print(f, len(rows), flush=True)
mk = []
os.makedirs(f'{C}/b', exist_ok=True)
for coin in ('bitcoin', 'ethereum'):
    for d in days:
        slug = f"what-price-will-{coin}-hit-on-{d.strftime('%B').lower()}-{d.day}-2026"; f = f'{C}/b/evt_{slug}.json'
        if not os.path.exists(f):
            j = get(f'https://gamma-api.polymarket.com/events?slug={slug}')
            if j is None: continue
            json.dump([{'slug': m['slug'], 'title': m.get('groupItemTitle'), 'tok': json.loads(m['clobTokenIds'])[0] if m.get('clobTokenIds') else None, 'op': m.get('outcomePrices'),
                        'end': m.get('endDate'), 'closed': m.get('closed')} for e in j for m in e.get('markets', [])], open(f, 'w'))
        mk += json.load(open(f))
print('markets', len(mk), flush=True)
for m in mk:
    if not m['tok'] or not m['end']: continue
    f = f"{C}/b/pht_{m['slug']}.json"
    if os.path.exists(f): continue
    T = int(dt.datetime.fromisoformat(m['end'].replace('Z', '+00:00')).timestamp())
    j = get(f"https://clob.polymarket.com/prices-history?market={m['tok']}&startTs={T-25*3600}&endTs={T}&fidelity=10")
    if j is not None: json.dump(j.get('history', []), open(f, 'w'))
print('done', flush=True)
