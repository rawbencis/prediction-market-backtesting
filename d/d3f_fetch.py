"""Fetch funding history (public REST), cached to cache/funding/<venue>_<asset>.csv (ts_s, hourly-equivalent rate as a fraction, raw rate, interval_h)."""
import json, os, time, urllib.request
T0, T1 = 1785542400, 1796688000  # 2026-08-01 00:00 .. 2026-12-08 00:00 UTC
def get(url, data=None):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data else None, headers={'Content-Type': 'application/json', 'User-Agent': 'research-client'})
    for k in range(4):
        try:
            r = json.load(urllib.request.urlopen(req, timeout=30)); time.sleep(0.55); return r
        except Exception as e:
            print('err', url[:80], repr(e)[:120], flush=True); time.sleep(3 * (k + 1))
    return None
os.makedirs('cache/funding', exist_ok=True)
for a in ('BTC', 'ETH', 'SOL'):
    f = f'cache/funding/hl_{a}.csv'
    if not os.path.exists(f):
        rows = []; t = T0 * 1000
        while t < T1 * 1000:
            r = get('https://api.hyperliquid.xyz/info', {'type': 'fundingHistory', 'coin': a, 'startTime': t, 'endTime': T1 * 1000})
            if not r: break
            rows += [(x['time'] // 1000, float(x['fundingRate'])) for x in r]
            if len(r) < 2 or r[-1]['time'] + 1 <= t: break
            t = r[-1]['time'] + 1
        open(f, 'w').write(''.join(f'{ts},{v},{v},1\n' for ts, v in sorted(set(rows))))
        print(f, len(rows), flush=True)
    f = f'cache/funding/bn_{a}.csv'
    if not os.path.exists(f):
        rows = []; t = T0 * 1000
        while t < T1 * 1000:
            r = get(f'https://fapi.binance.com/fapi/v1/fundingRate?symbol={a}USDT&startTime={t}&endTime={T1*1000}&limit=1000')
            if not r: break
            rows += [(x['fundingTime'] // 1000, float(x['fundingRate'])) for x in r]
            if len(r) < 1000: break
            t = r[-1]['fundingTime'] + 1
        rows = sorted(set(rows)); out = []
        for i, (ts, v) in enumerate(rows):
            ih = round((ts - rows[i - 1][0]) / 3600) if i else 8
            out.append(f'{ts},{v/max(ih,1)},{v},{ih}\n')
        open(f, 'w').write(''.join(out)); print(f, len(rows), flush=True)
    f = f'cache/funding/lt_{a}.csv'
    if not os.path.exists(f):
        mid = {'ETH': 0, 'BTC': 1, 'SOL': 2}[a]; rows = []; t = T0
        while t < T1:
            e = min(t + 400 * 3600, T1)
            r = get(f'https://mainnet.zklighter.elliot.ai/api/v1/fundings?market_id={mid}&resolution=1h&start_timestamp={t}&end_timestamp={e}&count_back=400')
            if r and r.get('fundings'):
                for x in r['fundings']:
                    v = float(x['rate']) / 100.0 * (1 if x['direction'] == 'long' else -1)
                    rows.append((int(x['timestamp']), v, x['rate'], x['direction'], x['value']))
            t = e
        rows = sorted(set(rows))
        open(f, 'w').write(''.join(f'{ts},{v},{raw},1,{d},{val}\n' for ts, v, raw, d, val in rows)); print(f, len(rows), flush=True)
