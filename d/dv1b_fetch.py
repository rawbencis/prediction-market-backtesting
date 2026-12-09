import json, os, time, gzip, datetime as dt, urllib.request
C = 'cache/d1/b'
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
mk = []
for coin in ('bitcoin', 'ethereum'):
    for k in range(61):
        d = dt.date(2026, 9, 1) + dt.timedelta(k)
        slug = f"{coin}-above-on-{d.strftime('%B').lower()}-{d.day}-2026"; f = f'{C}/ev_{slug}.json'
        if not os.path.exists(f):
            j = get(f'https://gamma-api.polymarket.com/events?slug={slug}')
            if j is None: continue
            json.dump([{'slug': m['slug'], 'K': m.get('groupItemTitle'), 'tok': json.loads(m['clobTokenIds'])[0] if m.get('clobTokenIds') else None, 'op': m.get('outcomePrices'),
                        'end': m.get('endDate'), 'closed': m.get('closed')} for e in j for m in e.get('markets', [])], open(f, 'w'))
        mk += json.load(open(f))
print('markets', len(mk), flush=True)
for m in mk:
    if not m['tok'] or not m['end']: continue
    f = f"{C}/ph_{m['slug']}.json"
    if os.path.exists(f): continue
    T = int(dt.datetime.fromisoformat(m['end'].replace('Z', '+00:00')).timestamp())
    j = get(f"https://clob.polymarket.com/prices-history?market={m['tok']}&startTs={T-30*3600}&endTs={T}&fidelity=10")
    if j is not None: json.dump(j.get('history', []), open(f, 'w'))
print('done', flush=True)
