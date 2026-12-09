import json, glob, re, collections
def kind(slug):
    s = slug or ''
    m = re.search(r'-updown-(5m|15m|1h|4h|1d)-', s)
    if m: return 'updown ' + m.group(1)
    if re.search(r'up-or-down', s): return 'updown hourly (legacy slug)'
    if '-above-' in s: return 'daily above-K'
    if re.search(r'price-on|between', s): return 'daily range'
    if re.search(r'hit|reach|dip', s): return 'touch (hit price)'
    if re.search(r'bitcoin|btc|ethereum|eth|solana|sol|xrp|doge|crypto', s): return 'other crypto'
    return 'non-crypto / unknown'
rows = []
for f in glob.glob('cache/lb/trades/*.json'):
    j = json.load(open(f)); t = j['trades']
    if not t: continue
    usd = collections.Counter(); n = collections.Counter(); days = set(); buy = 0
    for ts, side, p, sz, slug, out, cid in t:
        k = kind(slug); usd[k] += p * sz; n[k] += 1; days.add(ts // 86400); buy += side == 'BUY'
    tot = sum(usd.values()) or 1
    top = ', '.join(f"{k} {v/tot:.0%}" for k, v in usd.most_common(3))
    rows.append((j['rank'], j['wallet'], j['name'][:18], j['lb_pnl'], len(t), j['capped'], tot, len(days), buy / len(t), top))
print('| LB rank (month, crypto) | wallet | name | LB P&L $ (equity change) | trades 11-14..12-07 | $ traded | active days | buys | where the $ went |\n|---|---|---|---|---|---|---|---|---|')
for r in sorted(rows):
    print(f"| {r[0]} | `{r[1][:10]}` | {r[2]} | {r[3]:,.0f} | {r[4]:,}{'+' if r[5] else ''} | {r[6]:,.0f} | {r[7]} | {r[8]:.0%} | {r[9]} |")
