"""C15 (frozen/C15_plan.json): queue-aware resting maker on BTC 5m from the 5-level depth recording (~/feeds-rec/pmbook-HH.jsonl.gz).
Reads one hour at a time as a stream (zcat | grep), never the whole file in memory.
Usage: python nex/c15_deepmaker.py --day 2026-12-14 --hours 09-23 --out cache/c15    |    --report cache/c15
"""

import argparse
import bisect
import csv
import glob
import subprocess
import sys
from pathlib import Path

import numpy as np
import orjson
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nex.c1_report import boot
from nex.winners import load as load_winners

FEEDS = Path.home() / "feeds-rec"
DS, TTLS = (0, 1, 2), (30, 120)
LIVE_MS, STEP_MS = 300, 10_000
COLS = ["day", "e", "D", "ttl", "side", "x", "px", "q0", "cap", "left", "mo1", "mo5", "mo30", "set"]


def cents(p):
    return int(round(float(p) * 100))


class Win:
    def __init__(self, e):
        self.e, self.end = e, (e + 300) * 1000
        self.b, self.a = [], []  # [(cents, size)], best first
        self.mx, self.mm = [], []  # exchange ms, mid cents
        self.next = e * 1000 + STEP_MS
        self.pend, self.live = [], []  # orders: dict
        self.fills, self.sent = [], 0

    def level(self, side, px):
        for p, s in self.b if side == "b" else self.a:
            if p == px:
                return s
        return 0.0

    def book(self, x, b, a):
        self.b = [(cents(p), float(s)) for p, s in b]
        self.a = [(cents(p), float(s)) for p, s in a]
        if self.b and self.a:
            self.mx.append(x), self.mm.append((self.b[0][0] + self.a[0][0]) / 2)
        for o in self.live:
            if o["cap"]:
                o["q"] = min(o["q"], self.level(o["side"], o["px"]))
        self.clock(x)

    def clock(self, x):
        # activate pending
        if self.pend:
            keep = []
            for o in self.pend:
                if x < o["tl"]:
                    keep.append(o)
                    continue
                if (o["side"] == "b" and self.a and o["px"] >= self.a[0][0]) or (o["side"] == "a" and self.b and o["px"] <= self.b[0][0]):
                    continue  # post-only would cross
                o["q"] = o["q0"] = self.level(o["side"], o["px"])
                self.live.append(o)
            self.pend = keep
        # expire
        if self.live:
            self.live = [o for o in self.live if x < o["tx"] and x < self.end - 30_000]
        # new orders on the 10 s grid
        while x >= self.next:
            t = self.next
            self.next += STEP_MS
            if not (t - self.e * 1000 >= 10_000 and self.end - t >= 60_000 and self.b and self.a):
                continue
            mid = (self.b[0][0] + self.a[0][0]) / 2
            if not 20 <= mid <= 80:
                continue
            busy = {(o["D"], o["ttl"], o["side"], o["cap"]) for o in self.pend + self.live}
            for D in DS:
                for ttl in TTLS:
                    for side, px in (("b", self.b[0][0] - D), ("a", self.a[0][0] + D)):
                        if not 1 <= px <= 99:
                            continue
                        for cap in (1, 0):
                            if (D, ttl, side, cap) in busy:
                                continue
                            self.pend.append(dict(D=D, ttl=ttl, side=side, px=px, cap=cap, tl=t + LIVE_MS, tx=t + LIVE_MS + ttl * 1000))
                            self.sent += 1

    def trade(self, x, tok, side, p, sz):
        self.clock(x)
        up = cents(p) if tok == "up" else 100 - cents(p)
        hits_bids = (tok == "up") == (side == "SELL")  # taker SELL up, or taker BUY down
        if not self.live:
            return
        keep = []
        for o in self.live:
            mine = (o["side"] == "b") == hits_bids
            if not mine:
                keep.append(o)
                continue
            through = up < o["px"] if o["side"] == "b" else up > o["px"]
            if through or (up == o["px"] and sz > o["q"]):
                self.fills.append(dict(o, x=x))
                continue
            if up == o["px"]:
                o["q"] -= sz
            keep.append(o)
        self.live = keep

    def rows(self, day, w):
        mx, mm = np.array(self.mx, dtype=np.int64), np.array(self.mm)
        out = []
        for f in self.fills:
            sg = 1 if f["side"] == "b" else -1
            r = dict(day=day, e=self.e, D=f["D"], ttl=f["ttl"], side=f["side"], x=f["x"], px=f["px"], q0=round(f["q0"], 1), cap=f["cap"], left=round((self.end - f["x"]) / 1000, 1))
            for h, nm in ((1000, "mo1"), (5000, "mo5"), (30000, "mo30")):
                j = bisect.bisect_right(self.mx, f["x"] + h) - 1
                r[nm] = round(sg * (mm[j] - f["px"]), 2) if j >= 0 and f["x"] + h <= min(self.end, mx[-1]) else ""
            r["set"] = "" if w is None else sg * ((100 if w == "UP" else 0) - f["px"])
            out.append(r)
        return out


def run(a):
    W = load_winners("cache/winners.csv")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    h0, h1 = (int(v) for v in a.hours.split("-"))
    with open(out / f"fills-{a.day}.csv", "w", newline="") as fo, open(out / f"sent-{a.day}.csv", "w") as fs:
        wr = csv.DictWriter(fo, fieldnames=COLS)
        wr.writeheader()
        fs.write("day,e,sent\n")
        for h in range(h0, h1 + 1):
            f = FEEDS / a.day / f"pmbook-{h:02d}.jsonl.gz"
            if not f.exists():
                continue
            wins = {}
            p = subprocess.Popen(f"zcat {f} | grep -F 'btc-updown-5m-'", shell=True, stdout=subprocess.PIPE, bufsize=1 << 20)
            n = 0
            for ln in p.stdout:
                j = orjson.loads(ln)
                e = int(j["slug"].rsplit("-", 1)[1])
                x = j["x"]
                if not e * 1000 <= x < (e + 300) * 1000:
                    continue
                w = wins.get(e)
                if w is None:
                    w = wins[e] = Win(e)
                if "ev" in j:
                    w.trade(x, j["tok"], j["side"], j["p"], float(j["sz"]))
                elif j["tok"] == "up":
                    w.book(x, j["b"], j["a"])
                n += 1
            p.wait()
            nf = 0
            for e, w in sorted(wins.items()):
                rows = w.rows(a.day, W.get(f"btc-updown-5m-{e}"))
                wr.writerows(rows)
                fs.write(f"{a.day},{e},{w.sent}\n")
                nf += len(rows)
            print(a.day, f"{h:02d}", n, "lines", len(wins), "windows", nf, "fills", flush=True)


def report(p):
    x = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{p}/fills-*.csv"))], ignore_index=True)
    s = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{p}/sent-*.csv"))], ignore_index=True)
    sent = s.groupby("day").sent.sum() / (len(DS) * len(TTLS) * 2)  # per (cell, fill model)
    print("orders sent per cell (both sides):", sent.round(0).to_dict(), "| windows:", s.groupby("day").e.nunique().to_dict())
    print("| day | D ticks behind | TTL s | queue model | fills | fill share | queue ahead at go-live (median) | 1 s markout c | 5 s | 30 s | settlement c/share [90% CI] |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    ok, n = [], 0
    for (day, D, ttl, cap), g in x.groupby(["day", "D", "ttl", "cap"]):
        z = g.dropna(subset=["set"])
        lo, hi = boot(z["set"].values.astype(float), z.e.values) if len(z) >= 20 else (np.nan, np.nan)
        m1 = pd.to_numeric(g.mo1, errors="coerce").mean()
        if cap == 1 and day == "2026-12-14":
            n += 1
            if len(z) >= 100 and z["set"].mean() >= 0.5 and m1 > 0 and lo > 0:
                ok.append((D, ttl))
        print(f"| {day} | {D} | {ttl} | {'bounded by displayed size' if cap else 'prints only'} | {len(g)} | {len(g) / sent[day]:.1%} | {g.q0.median():.0f} | {m1:+.2f} | "
              f"{pd.to_numeric(g.mo5, errors='coerce').mean():+.2f} | {pd.to_numeric(g.mo30, errors='coerce').mean():+.2f} | {z['set'].mean():+.2f} [{lo:+.2f}, {hi:+.2f}] |")  # fmt: skip
    print(f"\nNEX cells: {n}; clearing the bar: {len(ok)} {ok}; expected by chance: 0.3")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--day")
    ap.add_argument("--hours", default="09-23")
    ap.add_argument("--out", default="cache/c15")
    ap.add_argument("--report")
    a = ap.parse_args()
    report(a.report) if a.report else run(a)
