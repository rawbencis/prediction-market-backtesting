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
COLS = ["day", "e", "D", "ttl", "pb", "X", "K", "dl", "side", "x", "px", "q0", "cap", "left", "mo1", "mo5", "mo30", "set"]
PULL = 0
THIN = 0
FAIR = 0
TF = 5
BOTH = 0  # C22: pull on either Binance feed (src 0 and src 1)
FADE = 0  # C21: quote against a book move that Binance did not make; TH (cents) is stored in K
IMB = 0  # C18: quote only the side the 5-level depth leans to; the ratio R is stored in K
REPR = 0  # C16c: improve order cancelled when the touch changes
ASSET = "btc"
BIN = 0  # C16b: best-level files; a level other than the best is not visible
THS, FXS = (0.25, 0.5), (0, 50, 100, 175)
BN = {}  # "T": ms array, "p": price array (Binance USD-M BTC, this hour)
KS, DLS = (300, 800), (150, 400)
PBS, XS = (1, 2), (0, 50, 100, 175, 250)
SIG = {}  # (pb, X, side) -> sorted list of ms at which orders on that side are pulled


def cents(p):
    return int(round(float(p) * 100))


class Win:
    def __init__(self, e):
        self.e, self.end = e, (e + TF * 60) * 1000
        self.b, self.a = [], []  # [(cents, size)], best first
        self.mx, self.mm = [], []  # exchange ms, mid cents
        self.next = e * 1000 + STEP_MS
        self.pend, self.live = [], []  # orders: dict
        self.lastpull = 0
        self.lastfade = {}
        self.fills, self.sent = [], 0

    def level(self, side, px):
        for p, s in self.b if side == "b" else self.a:
            if p == px:
                return s
        return 0.0

    def visible(self, side, px):
        """best-level data: our level's size is known if it is the best level, or if the best is worse (then it is empty)."""
        lv = self.b if side == "b" else self.a
        if not lv:
            return False
        return lv[0][0] <= px if side == "b" else lv[0][0] >= px

    def book(self, x, b, a):
        self.b = [(cents(p), float(s)) for p, s in b]
        self.a = [(cents(p), float(s)) for p, s in a]
        if self.b and self.a:
            self.mx.append(x), self.mm.append((self.b[0][0] + self.a[0][0]) / 2)
        for o in self.live:
            lv = self.level(o["side"], o["px"])
            if o["cap"] and (not BIN or self.visible(o["side"], o["px"])):
                o["q"] = min(o["q"], lv)
            if THIN and o["K"] and lv < o["K"] and o["cx"] > x + o["dl"]:
                o["cx"] = x + o["dl"]  # C15Q: the level thinned; our cancel lands dl ms later
        if REPR and self.b and self.a:
            tb, ta = self.b[0][0], self.a[0][0]
            for o in self.live + self.pend:
                if o["cx"] > x + o["dl"] and (ta - tb < 2 or (tb if o["side"] == "b" else ta) != o["t0"]):
                    o["cx"] = x + o["dl"]
        self.clock(x)
        if FADE:
            self.fade(x)

    def fade(self, x):
        if len(self.mx) < 2 or not (x - self.e * 1000 >= 10_000 and self.end - x >= 60_000) or not 20 <= self.mm[-1] <= 80:
            return
        j = bisect.bisect_right(self.mx, x - 300) - 1
        if j < 0 or self.mx[j] < x - 2300:
            return
        dm = self.mm[-1] - self.mm[j]
        if abs(dm) < 2:
            return
        i0 = int(np.searchsorted(BN["T"], x, "right")) - 1
        i1 = int(np.searchsorted(BN["T"], x - 1000, "right")) - 1
        if i1 < 0 or abs(BN["p"][i0] / BN["p"][i1] - 1) * 1e4 >= 0.5:
            return
        side = "a" if dm > 0 else "b"
        px = self.a[0][0] if side == "a" else self.b[0][0]
        segT, segp, P0 = BN["T"][i0 + 1 : i0 + 200_000], BN["p"][i0 + 1 : i0 + 200_000], BN["p"][i0]
        for th in (2, 3):
            if abs(dm) < th or x - self.lastfade.get(th, 0) < 5000:
                continue
            self.lastfade[th] = x
            for ttl in (5, 15):
                tl, tx = x + LIVE_MS, x + LIVE_MS + ttl * 1000
                w = segT <= tx
                hit = np.flatnonzero(segp[w] <= P0 * (1 - 0.25 / 1e4)) if side == "b" else np.flatnonzero(segp[w] >= P0 * (1 + 0.25 / 1e4))
                cx = int(segT[hit[0]]) + 175 if len(hit) else 10**18
                self.sent += 1
                if cx <= tl:
                    continue
                self.pend.append(dict(D=0, ttl=ttl, side=side, px=px, cap=1, pb=0.25, X=175, K=th, dl=0, cx=cx, pi=0, tl=tl, tx=tx, t0=px))

    def clock(self, x):
        # activate pending
        if self.pend:
            keep = []
            for o in self.pend:
                if x < o["tl"]:
                    keep.append(o)
                    continue
                if REPR and o["cx"] <= o["tl"]:
                    continue  # cancelled before it rests
                if (o["side"] == "b" and self.a and o["px"] >= self.a[0][0]) or (o["side"] == "a" and self.b and o["px"] <= self.b[0][0]):
                    continue  # post-only would cross
                if BIN and not self.visible(o["side"], o["px"]):
                    continue  # behind the touch at go-live: queue unknown, not counted
                o["q"] = o["q0"] = self.level(o["side"], o["px"])
                if THIN and o["K"] and o["q0"] < o["K"]:
                    o["cx"] = x + o["dl"]
                self.live.append(o)
            self.pend = keep
        # C15L: pulls on Binance moves (checked at most every 5 ms of exchange time)
        if PULL and x - self.lastpull >= 5 and (self.live or self.pend):
            self.lastpull = x
            alive = lambda o: bisect.bisect_right(SIG[(o["pb"], o["X"], o["side"])], x) == o["pi"]  # noqa: E731
            self.live = [o for o in self.live if alive(o)]
            self.pend = [o for o in self.pend if alive(o)]
        # expire
        if self.live:
            self.live = [o for o in self.live if x < o["tx"] and x < o["cx"] and x < self.end - 30_000]
        # new orders on the 10 s grid
        while x >= self.next and not FADE:
            t = self.next
            self.next += STEP_MS
            if REPR and (self.pend or self.live):
                self.pend = [o for o in self.pend if o["cx"] > t]
                self.live = [o for o in self.live if o["cx"] > t and t < o["tx"]]
            if not (t - self.e * 1000 >= 10_000 and self.end - t >= 60_000 and self.b and self.a):
                continue
            mid = (self.b[0][0] + self.a[0][0]) / 2
            if not 20 <= mid <= 80:
                continue
            busy = {(o["D"], o["ttl"], o["side"], o["cap"], o["pb"], o["X"], o["K"], o["dl"]) for o in self.pend + self.live}
            if FAIR:
                i0 = int(np.searchsorted(BN["T"], t, "right")) - 1
                if i0 < 0:
                    continue
                i1 = int(np.searchsorted(BN["T"], t + LIVE_MS + 30_000, "right"))
                segT, segp, P0 = BN["T"][i0 + 1 : i1], BN["p"][i0 + 1 : i1], BN["p"][i0]
                if BOTH:
                    k0 = max(int(np.searchsorted(BN["T2"], t, "right")) - 1, 0)
                    k1 = int(np.searchsorted(BN["T2"], t + LIVE_MS + 30_000, "right"))
                    sg2T, sg2p, P02 = BN["T2"][k0 + 1 : k1], BN["p2"][k0 + 1 : k1], BN["p2"][k0]
            if IMB:
                Bs, As = sum(z[1] for z in self.b), sum(z[1] for z in self.a)
            for D in (0,) if IMB or BOTH else (-1,) if REPR else ((0, -1) if ASSET != "btc" else (0, 1)) if PULL or THIN or FAIR else DS:  # C16: -1 = one tick inside the touch
                for ttl in (30,) if PULL or FAIR or REPR else (120,) if THIN else TTLS:
                    for side, px in (("b", self.b[0][0] - D), ("a", self.a[0][0] + D)):
                        if not 1 <= px <= 99 or (D < 0 and self.a[0][0] - self.b[0][0] < 2):
                            continue
                        if IMB:
                            rt = (Bs / As if side == "b" else As / Bs) if min(Bs, As) > 0 else 0.0
                        cfgs = [(1, 0.25, X, 0, 0) for X in (0, 175)] if BOTH else [(1, 0.25, X, R, 0) for R in (1.5, 3) for X in (0, 175) if rt >= R] if IMB else [(1, 0, 0, 0, dl) for dl in (50, 150)] if REPR else [(1, th, X, 0, 0) for th in THS for X in FXS] if FAIR else [(1, pb, X, 0, 0) for pb in PBS for X in XS] if PULL else [(1, 0, 0, K, dl) for K in KS for dl in DLS] if THIN else [(1, 0, 0, 0, 0), (0, 0, 0, 0, 0)]
                        for cap, pb, X, K, dl in cfgs:
                            if (D, ttl, side, cap, pb, X, K, dl) in busy:
                                continue
                            pi = 0
                            if PULL:
                                sg = SIG[(pb, X, side)]
                                pi = bisect.bisect_right(sg, t)
                                if pi and t - sg[pi - 1] < 2000:
                                    continue  # a pull on this side in the last 2 s
                            cx = 10**18
                            if FAIR:  # pb holds TH (bp): first Binance trade beyond P0 by TH against this side
                                hit = np.flatnonzero(segp <= P0 * (1 - pb / 1e4)) if side == "b" else np.flatnonzero(segp >= P0 * (1 + pb / 1e4))
                                if len(hit):
                                    cx = int(segT[hit[0]]) + X
                                if BOTH and len(sg2T):
                                    h2 = np.flatnonzero(sg2p <= P02 * (1 - pb / 1e4)) if side == "b" else np.flatnonzero(sg2p >= P02 * (1 + pb / 1e4))
                                    if len(h2):
                                        cx = min(cx, int(sg2T[h2[0]]) + X)
                                if cx <= t + LIVE_MS:
                                    self.sent += 1
                                    continue  # cancelled before it rests
                            lv_ = dl if REPR else LIVE_MS
                            self.pend.append(dict(D=D, ttl=ttl, side=side, px=px, cap=cap, pb=pb, X=X, K=K, dl=dl, cx=cx, pi=pi, tl=t + lv_, tx=t + lv_ + ttl * 1000, t0=px + D if side == "b" else px - D))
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
            r = dict(day=day, e=self.e, D=f["D"], ttl=f["ttl"], pb=f["pb"], X=f["X"], K=f["K"], dl=f["dl"], side=f["side"], x=f["x"], px=f["px"], q0=round(f["q0"], 1), cap=f["cap"], left=round((self.end - f["x"]) / 1000, 1))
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
    tag = "" if ASSET == "btc" else f"-{ASSET}"
    with open(out / f"fills-{a.day}{tag}.csv", "w", newline="") as fo, open(out / f"sent-{a.day}{tag}.csv", "w") as fs:
        wr = csv.DictWriter(fo, fieldnames=COLS)
        wr.writeheader()
        fs.write("day,e,sent\n")
        for h in range(h0, h1 + 1):
            f = FEEDS / a.day / f"pmbook-{h:02d}.jsonl.gz"
            if not f.exists():
                continue
            wins = {}
            if BIN:
                import dsim as d

                ai = d.ASSETS.index(ASSET)
                pm, tr = np.fromfile(d.REC / a.day / f"pm-{h:02d}.bin", d.PM_DT), np.fromfile(d.REC / a.day / f"tr-{h:02d}.bin", d.TR_DT)
                pm, tr = pm[(pm["a"] == ai) & (pm["tf"] == TF)], tr[(tr["a"] == ai) & (tr["tf"] == TF)]
                # one stream ordered by exchange ms, prints (kind 0) before book rows (kind 1) of the same ms
                key = np.concatenate([tr["x"].astype(np.int64) * 2, pm["x"].astype(np.int64) * 2 + 1])
                src = np.concatenate([np.arange(len(tr)), np.arange(len(pm))])
                o_ = np.argsort(key, kind="stable")
            if PULL or FAIR:
                import dsim as d

                bn = np.fromfile(d.REC / a.day / f"bn-{h:02d}.bin", d.BN_DT)
                if BOTH:
                    b2 = bn[(bn["src"] == 0) & (bn["a"] == d.ASSETS.index(ASSET))]
                    b2 = b2[np.argsort(b2["T"], kind="stable")]
                    BN["T2"], BN["p2"] = b2["T"].astype(np.int64), b2["p"]
                bn = bn[(bn["src"] == 1) & (bn["a"] == d.ASSETS.index(ASSET))]
                bn = bn[np.argsort(bn["T"], kind="stable")]
                T, pr = bn["T"].astype(np.int64), bn["p"]
                BN["T"], BN["p"] = T, pr
                jj = np.searchsorted(T, T - 500, "right") - 1
                r = np.where(jj >= 0, (pr / pr[np.maximum(jj, 0)] - 1) * 1e4, 0.0)
                for pb in PBS:
                    for X in XS:
                        SIG[(pb, X, "a")] = (T[r >= pb] + X).tolist()  # up move: asks are in danger
                        SIG[(pb, X, "b")] = (T[r <= -pb] + X).tolist()
            if BIN:
                n = 0
                for kq, iq in zip(key[o_].tolist(), src[o_].tolist()):
                    if kq & 1:
                        r_ = pm[iq]
                        e, x = int(r_["e"]), kq >> 1
                        if not e * 1000 <= x < (e + TF * 60) * 1000:
                            continue
                        w = wins.get(e) or wins.setdefault(e, Win(e))
                        w.book(x, [[r_["b"] / 1e4, r_["bs"]]] if r_["b"] else [], [[r_["k"] / 1e4, r_["ks"]]] if r_["k"] else [])
                    else:
                        r_ = tr[iq]
                        e, x = int(r_["e"]), kq >> 1
                        if not e * 1000 <= x < (e + TF * 60) * 1000:
                            continue
                        w = wins.get(e) or wins.setdefault(e, Win(e))
                        w.trade(x, "up" if r_["tok"] == 0 else "down", "BUY" if r_["sd"] == 0 else "SELL", r_["p"] / 1e4, float(r_["sz"]))
                    n += 1
                nf = 0
                for e, w in sorted(wins.items()):
                    rows = w.rows(a.day, W.get(f"{ASSET}-updown-{TF}m-{e}"))
                    wr.writerows(rows)
                    fs.write(f"{a.day},{e},{w.sent}\n")
                    nf += len(rows)
                print(a.day, ASSET, f"{h:02d}", n, "rows", len(wins), "windows", nf, "fills", flush=True)
                continue
            p = subprocess.Popen(f"zcat {f} | grep -F '{ASSET}-updown-{TF}m-'", shell=True, stdout=subprocess.PIPE, bufsize=1 << 20)
            n = 0
            for ln in p.stdout:
                j = orjson.loads(ln)
                e = int(j["slug"].rsplit("-", 1)[1])
                x = j["x"]
                if not e * 1000 <= x < (e + TF * 60) * 1000:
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
                rows = w.rows(a.day, W.get(f"{ASSET}-updown-{TF}m-{e}"))
                wr.writerows(rows)
                fs.write(f"{a.day},{e},{w.sent}\n")
                nf += len(rows)
            print(a.day, f"{h:02d}", n, "lines", len(wins), "windows", nf, "fills", flush=True)


def report(p):
    x = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{p}/fills-*.csv"))], ignore_index=True)
    s = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{p}/sent-*.csv"))], ignore_index=True)
    pull = "pb" in x.columns and (x.pb > 0).any()
    ncell = x.groupby(["D", "pb", "X"]).ngroups if pull else len(DS) * len(TTLS) * 2
    sent = s.groupby("day").sent.sum() / ncell  # per cell
    print("orders sent per cell (both sides):", sent.round(0).to_dict(), "| windows:", s.groupby("day").e.nunique().to_dict())
    print("| day | D ticks behind | TTL s | queue model | fills | fill share | queue ahead at go-live (median) | 1 s markout c | 5 s | 30 s | settlement c/share [90% CI] |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    ok, n = [], 0
    if "K" in x.columns and (x.K > 0).any():
        per = s.groupby("day").sent.sum() / (2 * len(KS) * len(DLS))
        print("| day | D | K shares | DL ms | fills | fills per order sent | queue ahead at go-live (median) | 1 s markout c | 5 s | 30 s | settlement c/share [90% CI] |")
        print("|---|---|---|---|---|---|---|---|---|---|---|")
        for (day, D, K, dl), g in x.groupby(["day", "D", "K", "dl"]):
            z = g.dropna(subset=["set"])
            lo, hi = boot(z["set"].values.astype(float), z.e.values) if len(z) >= 20 else (np.nan, np.nan)
            m1 = pd.to_numeric(g.mo1, errors="coerce").mean()
            if day == "2026-12-14":
                n += 1
                if len(z) >= 100 and z["set"].mean() >= 0.5 and m1 > 0 and lo > 0:
                    ok.append((D, K, dl))
            print(f"| {day} | {D} | {K} | {dl} | {len(g)} | {len(g) / per[day]:.1%} | {g.q0.median():.0f} | {m1:+.2f} | {pd.to_numeric(g.mo5, errors='coerce').mean():+.2f} | "
                  f"{pd.to_numeric(g.mo30, errors='coerce').mean():+.2f} | {z['set'].mean():+.2f} [{lo:+.2f}, {hi:+.2f}] |")  # fmt: skip
        print(f"\nNEX cells: {n}; clearing the bar: {len(ok)} {ok}; expected by chance: 0.4")
        return
    if pull:
        print("| D | PB bp | X ms | fills | fills per order sent (all cells pooled denominator) | 1 s markout c | 5 s | 30 s | settlement c/share [90% CI] |")
        print("|---|---|---|---|---|---|---|---|---|")
        for (D, pb, X), g in x.groupby(["D", "pb", "X"]):
            z = g.dropna(subset=["set"])
            lo, hi = boot(z["set"].values.astype(float), z.e.values) if len(z) >= 20 else (np.nan, np.nan)
            m1 = pd.to_numeric(g.mo1, errors="coerce").mean()
            if X == 175:
                n += 1
                if len(z) >= 100 and z["set"].mean() >= 0.5 and m1 > 0 and lo > 0:
                    ok.append((D, pb))
            print(f"| {D} | {pb} | {X} | {len(g)} | {len(g) / sent.iloc[0]:.1%} | {m1:+.2f} | {pd.to_numeric(g.mo5, errors='coerce').mean():+.2f} | "
                  f"{pd.to_numeric(g.mo30, errors='coerce').mean():+.2f} | {z['set'].mean():+.2f} [{lo:+.2f}, {hi:+.2f}] |")  # fmt: skip
        print(f"\nX = 175 cells: {n}; clearing the bar: {len(ok)} {ok}; expected by chance: 0.2")
        return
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
    ap.add_argument("--pull", type=int, default=0)
    ap.add_argument("--thin", type=int, default=0)
    ap.add_argument("--fair", type=int, default=0)
    ap.add_argument("--asset", default="btc")
    ap.add_argument("--src", default="depth")
    ap.add_argument("--repr", type=int, default=0)
    ap.add_argument("--tf", type=int, default=5)
    ap.add_argument("--imb", type=int, default=0)
    ap.add_argument("--fade", type=int, default=0)
    ap.add_argument("--both", type=int, default=0)
    a = ap.parse_args()
    BOTH = a.both
    FADE = a.fade
    IMB = a.imb
    TF = a.tf
    REPR = a.repr
    if REPR:
        STEP_MS = 1000
    PULL, THIN, FAIR, ASSET, BIN = a.pull, a.thin, a.fair, a.asset, int(a.src == "bin")
    if ASSET != "btc":
        THS, FXS = (0.5, 1.0), (0, 100, 175)
    report(a.report) if a.report else run(a)
