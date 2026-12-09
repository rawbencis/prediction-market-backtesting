"""Daily table of a shadow's log directory. usage: python shadow/summary.py ~/shadows/<id> [--cell-only]
Counts per UTC day: decisions, signals, fills at +1,000 ms, share still hittable at each delay, settled net c/share
(fills only, after fee), and the paper value of all signals at the seen ask for comparison."""
import collections
import glob
import json
import sys

d = sys.argv[1].rstrip("/")
cell_only = "--cell-only" in sys.argv
days = collections.OrderedDict()
sig_cell = {}
for f in sorted(glob.glob(f"{d}/*.jsonl")):
    day = f.split("/")[-1][:10]
    s = days.setdefault(day, collections.Counter())
    nets, papers, hb = [], [], None
    for line in open(f):
        try:
            e = json.loads(line)
        except Exception:
            continue
        ev = e.get("ev")
        key = (e.get("slug"), e.get("off", e.get("h")))
        if ev == "signal":
            sig_cell[key] = e.get("in_cell", True)
        if cell_only and ev in ("signal", "check", "fill", "nofill", "settle") and not sig_cell.get(key, True):
            continue
        if ev in ("decision", "signal", "fill", "nofill", "error", "quote"):
            s[ev] += 1
        elif ev == "check":
            s[f"chk{e['ms']}"] += 1
            s[f"hit{e['ms']}"] += bool(e.get("hittable"))
        elif ev == "settle":
            s["settled"] += 1
            papers.append(e["net_at_seen_ask"])
            if e.get("net") is not None:
                nets.append(e["net"])
                s["wins"] += e["win"] > 0.5
        elif ev == "hb":
            hb = e
    s["net_sum"], s["net_n"], s["paper_sum"], s["paper_n"] = sum(nets), len(nets), sum(papers), len(papers)
    s["hb"] = hb
print("| day (UTC) | decisions | signals | fills at +1 s | hittable +250 / +500 / +1,000 / +2,000 ms | settled fills | win | net c/share (fills) | c/share at the seen ask (all settled signals) | errors |")
print("|---|---|---|---|---|---|---|---|---|---|")
tot = collections.Counter()
for day, s in days.items():
    h = " / ".join(f"{100*s[f'hit{m}']/s[f'chk{m}']:.0f}%" if s[f"chk{m}"] else "-" for m in (250, 500, 1000, 2000))
    net = f"{100*s['net_sum']/s['net_n']:+.2f}" if s["net_n"] else "-"
    pap = f"{100*s['paper_sum']/s['paper_n']:+.2f}" if s["paper_n"] else "-"
    win = f"{100*s['wins']/s['net_n']:.0f}%" if s["net_n"] else "-"
    print(f"| {day} | {s['decision']} | {s['signal']} | {s['fill']} | {h} | {s['net_n']} | {win} | {net} | {pap} | {s['error']} |")
    for k in ("signal", "fill", "net_sum", "net_n", "paper_sum", "paper_n"):
        tot[k] += s[k]
if tot["net_n"]:
    print(f"\nAll days: {tot['signal']} signals, {tot['fill']} fills, {tot['net_n']} settled fills, net {100*tot['net_sum']/tot['net_n']:+.2f} c/share; all settled signals at the seen ask {100*tot['paper_sum']/max(tot['paper_n'],1):+.2f} c/share.")
last = [s["hb"] for s in days.values() if s.get("hb")]
if last:
    print("\nLast heartbeat:", json.dumps(last[-1]))
