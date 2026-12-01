"""R3T rerun (frozen/R3T_plan.json part3): a copy of the frozen R-D3 evaluator (~/dublin-retest/frozen/rd3-code, commit 9113475)
with only these changes:
  - output ~/r3t-out/r3t-<day>.csv (never ~/rd3-res); fut signal and dublin scenario only
  - domain widened to 5-300 s left and seen ask 1-90c (union of the R3T tail domain 5-120 s / 1-90c and the R-D3 control
    domain 30-300 s / 10-90c; the analysis selects); limit = seen ask + 1c unchanged
  - taker hold in {50, 150, 250, 320} ms: one row per signal x hold
  - pessimistic fill flag: filled AND >= 5 shares at <= limit in the book in force at match + 100 ms
  - census fee rate by window (reports/dublin/fees_by_window.csv; 0.05 after its last row) stored next to the 0.07 fee
  - OhioAI (census wallet 0x1292..a5a6) BUY of the same token with match time within +-1 s of our match
  - winners read from the existing cache only (no network, no writes to ~/dublin-retest/winners.csv)
Usage: python r3t/rd3_eval.py --day 2026-11-15
"""
import argparse, csv, sys, time
from pathlib import Path

import numpy as np
import pandas as pd

import dsim as d

OUTD = Path.home() / "r3t-out"
FEES = Path(__file__).resolve().parents[1] / "reports" / "dublin" / "fees_by_window.csv"
OHIO = bytes.fromhex("129246beaac356e104c397f0985c11b7469be5a6")
HOLDS = (50, 150, 250, 320)
PESS_MS, OHIO_MS = 100, 1000
FIRST_DAY = "2026-11-15"
SRC = {"fut": 1}
M_BP, LOOK_MS, DEBOUNCE_MS = 2.0, 500, 2000
LEFT_MIN, LEFT_MAX, ASK_MIN, ASK_MAX = 5, 300, 100, 9000
SIZE, CAP, HOLD, DECIDE_MS, SEND_DEFAULT = 5.0, 100, 50, 1, 22.0
TOKYO = dict(bn=2.0, book=116.0, send=120.0)
COLO = dict(book=1.0, send=1.0)


def signals(bn, src):
    """BTC Binance trades of src: (trade ms T, local receipt ms, side +1/-1) where the trade completes a >= 2 bp move vs
    the last price at or before T - 500 ms; 2 s debounce."""
    b = bn[(bn["src"] == src) & (bn["a"] == 0)]
    b = b[np.argsort(b["T"], kind="stable")]
    T, p, L = b["T"].astype(np.int64), b["p"], b["l"] / 1000.0
    j = np.searchsorted(T, T - LOOK_MS, "right") - 1
    ok = j >= 0
    r = np.where(ok, (p / p[np.maximum(j, 0)] - 1) * 1e4, 0.0)
    out, last = [], -10**15
    for i in np.flatnonzero(np.abs(r) >= M_BP):
        if T[i] - last >= DEBOUNCE_MS:
            out.append((int(T[i]), float(L[i]), 1 if r[i] > 0 else -1))
            last = T[i]
    return out


def seen_local(m):
    """-> f(t_local_ms) = index of the newest-by-exchange-time book row received on this box by t (or -1)."""
    B = m["book"]
    o = np.argsort(B["l"], kind="stable")
    lsorted = B["l"][o] / 1000.0
    best = np.maximum.accumulate(o)  # rows are in exchange-time order, so the max index = newest exchange time
    return lambda t: int(best[k]) if (k := int(np.searchsorted(lsorted, t, "right")) - 1) >= 0 else -1


def seen_ask(B, i, tok):
    if i < 0 or (B["b"][i] == 0 and B["k"][i] == 0):
        return None
    a = int(B["k"][i]) if tok == 0 else (10000 - int(B["b"][i]) if B["b"][i] else 0)
    return a if a else None


def send_p50(day, path=Path.home() / "order-probe.csv"):
    """Day's median send -> exchange-visible (ms) from the order probe; 22 ms if unmeasured."""
    try:
        v = [float(r["send_to_ex_visible"]) for r in csv.DictReader(open(path))
             if r.get("send_to_ex_visible") not in ("", None) and time.strftime("%Y-%m-%d", time.gmtime(int(r["t_send"]) / 1000)) == day]
    except (OSError, KeyError, ValueError):
        v = []
    v = [x for x in v if 0 < x < 2000]  # <= 0: probe detector caught another trader's order
    return float(np.median(v)) if v else SEND_DEFAULT


def fee_rates(path=FEES):
    """btc 5m census fee rate by window start (epoch s); windows after the last row -> 0.05."""
    f = pd.read_csv(path)
    f = f[(f["asset"] == "btc") & (f["tf"] == "5m")]
    e = (pd.to_datetime(f["window_start_utc"]).astype("int64") // 10**9).astype(int)
    r = dict(zip(e, f["fee_rate"]))
    last = int(e.max())
    return lambda w: (0.05 if w > last else (float(r[w]) if w in r and pd.notna(r[w]) else float("nan")))


def ohio_buys(day, mk, root=d.REC):
    """{(epoch, tok): sorted match ms} of OhioAI's census BUY rows (btc 5m) on `day`. Match ms = exchange ms of the
    recorded print with the same tx hash (earliest), else trade_ts * 1000. Rows of other wallets are dropped per file."""
    from act_rec import ACT_DT
    dt = np.dtype(ACT_DT)
    parts = []
    for f in sorted((Path(root) / day).glob("act-*.bin")):
        x = np.fromfile(f, dtype=dt, count=f.stat().st_size // dt.itemsize)
        parts.append(x[(x["w"] == OHIO) & (x["a"] == 0) & (x["tf"] == 5) & (x["sd"] == 0)].copy())
    a = np.concatenate(parts) if parts else np.zeros(0, dt)
    txx = {}
    for m in mk.values():
        P = m["pr"]
        if P["tx"] is None:
            continue
        for t, xp in zip(P["tx"].tolist(), P["x_print"].tolist()):
            t = bytes(t).rstrip(b"\0")
            if t not in txx or xp < txx[t]:
                txx[t] = xp
    out = {}
    for r in a:
        T = txx.get(bytes(r["tx"]).rstrip(b"\0"), int(r["ts"]) * 1000)
        out.setdefault((int(r["e"]), int(r["tok"])), []).append(int(T))
    return {k: np.sort(np.array(v, np.int64)) for k, v in out.items()}


def evaluate(mk, sigs, src, winners, send_ms, rate, ohio):
    rows = []
    seen_fns = {}
    for T, lrx, sgn in sigs:
        tok = 0 if sgn > 0 else 1
        dec = lrx + DECIDE_MS  # dublin: Binance as received on this box
        e = int(dec // 1000) // 300 * 300
        left = e + 300 - dec / 1000
        m = mk.get(("btc", 5, e))
        if m is None or not LEFT_MIN <= left <= LEFT_MAX:
            continue
        B = m["book"]
        f = seen_fns.setdefault(e, seen_local(m))
        i = f(dec)
        arr = dec + send_ms
        ask = seen_ask(B, i, tok)
        if ask is None or not ASK_MIN <= ask <= ASK_MAX:
            continue
        w = winners.get(d.slug(("btc", 5, e)))
        ob = ohio.get((e, tok))
        for hold in HOLDS:
            match = arr + hold
            mt = int(np.ceil(match))
            fl = d.taker(m, mt, tok, ask + CAP, SIZE)  # real order: other takers first, nothing excluded
            row = dict(src=src, scn="dublin", hold=hold, T=T, decide=round(dec, 1), match=mt, e=e, left_s=round(left, 1),
                       sgn=sgn, tok=tok, seen_ask=ask, limit=ask + CAP, filled=int(fl is not None), winner=w or "",
                       fee_rate=rate(e))
            if fl:
                ip = d.state(m, mt + PESS_MS, strict=False)
                pess = False
                if ip >= 0 and not (B["b"][ip] == 0 and B["k"][ip] == 0):
                    lvl, sh = (int(B["k"][ip]), float(B["ks"][ip])) if tok == 0 else (int(B["b"][ip]), float(B["bs"][ip]))
                    px2 = lvl if tok == 0 else 10000 - lvl
                    pess = lvl != 0 and px2 <= ask + CAP and sh >= SIZE - 1e-9
                fee_c = 100 * fl["fee"] / fl["size"]
                mid2 = d.mid(m, fl["x"] + 2000, tok)
                gross = ((100.0 if (w == "UP") == (tok == 0) else 0.0) - fl["px"] / 100) if w else None
                n_oh = int(((ob >= mt - OHIO_MS) & (ob <= mt + OHIO_MS)).sum()) if ob is not None else 0
                row.update(px=fl["px"], size=fl["size"], fee_c=round(fee_c, 4), pess=int(pess), ohio=n_oh,
                           gross_c=round(gross, 4) if gross is not None else "",
                           pnl_c=round(gross - fee_c, 4) if gross is not None else "",
                           mo2g_c=round((mid2 - fl["px"]) / 100, 4) if mid2 is not None else "")
            rows.append(row)
    return rows


def run(day, root=d.REC, out=OUTD, probe=Path.home() / "order-probe.csv", winners=None):
    if day < FIRST_DAY:
        raise SystemExit("R-D3 counts from 2026-11-15")
    mk, _, bn = d.load_day(day, root=root, asset="btc", tf=5)
    W = winners if winners is not None else d.winners()  # cached only: no fetch, no write
    have = sum(d.slug(k) in W for k in mk)
    print(f"{day}: winners {have}/{len(mk)} (windows without a winner keep filled rows with blank pnl)", flush=True)
    send = send_p50(day, probe)
    rate, ohio = fee_rates(), ohio_buys(day, mk, root)
    rows = []
    for name, src in SRC.items():
        rows += evaluate(mk, signals(bn, src), name, W, send, rate, ohio)
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out / f"r3t-{day}.csv", index=False)
    print(f"{day}: wrote {len(rows)} rows, send p50 {send:.1f} ms, ohio buy keys {len(ohio)}", flush=True)
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", required=True)
    sys.exit(run(ap.parse_args().day))
