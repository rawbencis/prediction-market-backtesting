"""Counts from probe logs (dry or live): hours watched, strike timing, near episodes, triggers, costs, sizes, skips.
No outcomes, no P&L.   python hp1/dry_summary.py DIR [--mode dry]"""
import argparse, collections, json, statistics as st, time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("dir", type=Path)
ap.add_argument("--mode", default="dry")
A = ap.parse_args()
R = [json.loads(x) for f in sorted(A.dir.glob("????-??-??.jsonl")) for x in f.read_text().splitlines()]
R = [r for r in R if r.get("mode") == A.mode]
hm = lambda T: time.strftime("%m-%d %H:%M", time.gmtime(T + 2700))
by = collections.defaultdict(list)
for r in R:
    if "T" in r and "asset" in r:
        by[(r["asset"], r["T"])].append(r)
print(f"records {len(R)}  from {time.strftime('%F %T', time.gmtime(R[0]['t']))} to {time.strftime('%F %T', time.gmtime(R[-1]['t']))} UTC")
print("\nasset-hour         lo   strikes_at_s  near  near_dur_s(sum/max)  min_cost  triggers  pairs  lone  nofill  skips")
tot = collections.Counter()
for (a, T), rs in sorted(by.items(), key=lambda x: (x[0][1], x[0][0])):
    h = next((r for r in rs if r["kind"] == "hour"), None)
    end = next((r for r in rs if r["kind"] == "hour_end"), None)
    nr = [r for r in rs if r["kind"] == "near"]
    tr = [r for r in rs if r["kind"] == "trigger"]
    sk = collections.Counter(r["reason"] for r in rs if r["kind"] == "skip")
    cnt = (end or {}).get("counts", {})
    sk_n = {k[5:]: v for k, v in cnt.items() if k.startswith("skip_")} or dict(sk)
    dead = (end or {}).get("dead") or next((r["reason"] for r in rs if r["kind"] == "skip" and r["reason"] in
                                            ("strike_missing", "strikes_equal", "markets_missing")), None)
    durs = [r["dur_s"] for r in nr]
    mc = min([r["min_cost"] for r in nr], default=None)
    print(f"{a} {hm(T)}  {(h or {}).get('lo') or '-':>4}  {(h or {}).get('strikes_at', '-'):>12}  {len(nr):>4}  "
          f"{(f'{sum(durs):.1f}/{max(durs):.1f}' if durs else '-'):>19}  {(f'{mc:.4f}' if mc else '-'):>8}  {len(tr):>8}  "
          f"{cnt.get('pair', 0):>5}  {cnt.get('lone_leg', 0):>4}  {cnt.get('nofill', 0):>6}  {dead or sk_n or ''}")
    tot["hours"] += 1
    tot["hours_live"] += h is not None and not dead
    tot["near"] += len(nr)
    tot["near_hard"] += sum(r["hard"] for r in nr)
    tot["triggers"] += len(tr)
    for k, v in sk_n.items():
        tot[f"skip_{k}"] += v
print("\ntotals", dict(tot))
print("\nlowest pair cost per asset-hour in T+45..T+60 (log only): with >= 5 sh both sides | any size")
for (a, T), rs in sorted(by.items(), key=lambda x: (x[0][1], x[0][0])):
    b = next((r.get("best") for r in rs if r["kind"] == "hour_end"), None)
    if b is not None:
        f = lambda x: f"{x['cost']:.4f} (asks {x['q'][0]}/{x['q'][2]}, sizes {x['q'][1]:g}/{x['q'][3]:g}, {x['sec_left']:.0f}s left)" if x else "-"
        print(f"  {a} {hm(T)}  {f(b.get('min5'))} | {f(b.get('any'))}")
nr = [r for r in R if r["kind"] == "near"]
if nr:
    d = sorted(r["dur_s"] for r in nr)
    print(f"near episodes {len(d)}: duration median {st.median(d):.2f}s, p90 {d[int(0.9 * (len(d) - 1))]:.2f}s, max {d[-1]:.2f}s; "
          f"min cost per episode median {st.median(r['min_cost'] for r in nr):.4f}; sec_left at start median {st.median(r['sec_left'] for r in nr):.0f}s")
tr = [r for r in R if r["kind"] == "trigger"]
for r in tr:
    print(f"trigger {r['id']}: sec_left {r['sec_left']}, ask_lo {r['ask_lo']} ({r['size_lo']} sh), ask_hi {r['ask_hi']} ({r['size_hi']} sh), cost {r['cost']}")
od = [r for r in R if r["kind"] == "order"]
if od:
    print("orders:", collections.Counter((r["leg"], r["status"]) for r in od))
st_ = [r for r in R if r["kind"] == "hour"]
if st_:
    print("strike sources:", collections.Counter(tuple(sorted(v.split(":")[-1] if ":" in v else v for v in r["src"].values())) for r in st_),
          "strikes_at (s after T+45m):", sorted(r["strikes_at"] for r in st_))
hl = [r for r in R if r["kind"] == "health"]
if hl:
    print(f"health: {len(hl)} records, reconnects {sum(r['reconnects'] for r in hl)}, "
          f"lag_ms_avg median {st.median([r['lag_ms_avg'] for r in hl if r['lag_ms_avg'] is not None] or [0]):.0f}, "
          f"errors {sum(r['kind'] == 'error' for r in R)}, log bytes/day max {max(r['log_bytes'] for r in hl)}")
