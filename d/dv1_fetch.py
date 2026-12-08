"""DV1 data fetch (public REST, cached, <= 2 req/s per host). Dates 2026-11-01..2026-12-08."""
import json, os, time, gzip, datetime as dt, urllib.request
C = 'cache/d1'; os.makedirs(C, exist_ok=True)
def get(url, gz=False):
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
days = [dt.date(2026, 11, 1) + dt.timedelta(d) for d in range(38)]
mk = []
for coin in ('bitcoin', 'ethereum'):
    for d in days:
        slug = f"{coin}-above-on-{d.strftime('%B').lower()}-{d.day}-2026"; f = f'{C}/ev_{slug}.json'
        if not os.path.exists(f):
            j = get(f'https://gamma-api.polymarket.com/events?slug={slug}')
            if j is None: continue
            keep = [{'slug': m['slug'], 'K': m.get('groupItemTitle'), 'tok': json.loads(m['clobTokenIds'])[0] if m.get('clobTokenIds') else None, 'op': m.get('outcomePrices'),
                     'end': m.get('endDate'), 'vol': m.get('volume'), 'closed': m.get('closed'), 'fee': m.get('feeSchedule')} for e in j for m in e.get('markets', [])]
            json.dump(keep, open(f, 'w'))
        for m in json.load(open(f)): mk.append((coin, d, m))
print('markets', len(mk), flush=True)
for coin, d, m in mk:
    if not m['tok'] or not m['end']: continue
    f = f"{C}/ph_{m['slug']}.json"
    if os.path.exists(f): continue
    T = int(dt.datetime.fromisoformat(m['end'].replace('Z', '+00:00')).timestamp())
    j = get(f"https://clob.polymarket.com/prices-history?market={m['tok']}&startTs={T-30*3600}&endTs={T}&fidelity=10")
    if j is not None: json.dump(j.get('history', []), open(f, 'w'))
print('prices done', flush=True)
T0, T1 = 1793404800000, 1796756400000  # 2026-10-31 00:00 .. 2026-12-08 17:00 UTC
for sym in ('BTCUSDT', 'ETHUSDT'):
    f = f'{C}/kl_{sym}.csv'
    if os.path.exists(f): continue
    rows = []; t = T0
    while t < T1:
        j = get(f'https://api.binance.com/api/v3/klines?symbol={sym}&interval=1m&startTime={t}&limit=1000')
        if not j: break
        rows += [(k[0] // 1000, k[4]) for k in j]; t = j[-1][0] + 60000
    open(f, 'w').write(''.join(f'{a},{b}\n' for a, b in rows)); print(f, len(rows), flush=True)
for cur in ('BTC', 'ETH'):
    f = f'{C}/dbt_{cur}.csv'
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
print('done', flush=True)
