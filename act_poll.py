"""Up/down census from the public Data API (replaces act_rec.py rec, whose RTDS activity stream stopped
carrying crypto up/down trades when the V2 markets started, 2026-12-01 19:00 UTC).

After each 5m/15m window of btc/eth/sol/xrp/doge closes (+ LAG_S), fetch all its fills from
data-api /v2/trades (taker_only=false, then taker_only=true to mark the taker rows) and append ACT_REC rows to
OUT/YYYY-MM-DD/act-HH.bin by trade time. Same file format as act_rec.py, so act_rec.py top/pnl/profile/fills work.
Differences: env ms = 0 (no stream latency); fee = rate*p*(1-p)*size on taker rows, 0 on maker rows
(rate 0.05 BTC, 0.01 others, as since 2026-11-21); tx hash dedup per market.

  python3 act_poll.py run  --out ~/shadow-rec                    (systemd: updown-act-poll)
  python3 act_poll.py check                                      (last closed BTC 5m window: fills, takers, wallets; writes nothing)
  python3 act_poll.py backfill --out ~/shadow-rec --since 2026-12-01T19:00 [--until 2026-12-09T19:00]
Read-only, no keys. ~2 requests/s max.
"""

import argparse
import calendar
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from act_rec import ACT_REC, ASSETS

GAMMA = "https://gamma-api.polymarket.com/markets?slug="
DATA = "https://data-api.polymarket.com/v2/trades"
LAG_S, LOOKBACK_S, GAP_S = 180, 3600, 0.5
UA = {"User-Agent": "updown-census/1.0", "Accept-Encoding": "identity"}


def get(url):
    for i in range(6):
        time.sleep(GAP_S)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(float(e.headers.get("Retry-After") or 2 ** i))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            time.sleep(2 ** i)
    raise RuntimeError("giving up: " + url[:120])


def fee_rate(asset):
    return 0.05 if asset == "btc" else 0.01


def trades(cid, taker_only):
    out, cur = [], None
    while True:
        q = {"condition": cid, "taker_only": str(taker_only).lower(), "limit": 1000}
        if cur:
            q["cursor"] = cur
        r = get(DATA + "?" + urllib.parse.urlencode(q))
        out += r.get("data") or []
        cur = (r.get("pagination") or {}).get("next_cursor")
        if not cur:
            return out


def key(t):
    return (t.get("transaction_hash"), str(t.get("proxy_wallet")).lower(), t.get("side"), t.get("token_id"),
            round(float(t.get("size") or 0), 6), round(float(t.get("price") or 0), 6))


def tok_index(t):
    o = str(t.get("outcome") or "").lower()
    if o in ("up", "down"):
        return 0 if o == "up" else 1
    return t.get("outcome_index") if t.get("outcome_index") in (0, 1) else None


def _b(h, n):
    h = str(h or "")
    try:
        return bytes.fromhex(h[2:] if h.startswith("0x") else h)[:n].ljust(n, b"\0")
    except ValueError:
        return None


def rows(asset, tf, epoch, all_t, taker_t, lus):
    """Data API fills of one market -> [(trade ts, ACT_REC bytes)], deduplicated."""
    tk, seen, out = {key(t) for t in taker_t}, set(), []
    for t in all_t:
        k = key(t)
        if k in seen:
            continue
        seen.add(k)
        tok, sd = tok_index(t), {"BUY": 0, "SELL": 1}.get(str(t.get("side")).upper())
        w, tx = _b(t.get("proxy_wallet"), 20), _b(t.get("transaction_hash"), 32)
        try:
            p, sz, ts = float(t["price"]), float(t["size"]), int(t["timestamp"])
        except (KeyError, TypeError, ValueError):
            continue
        if tok is None or sd is None or w is None or tx is None:
            continue
        fee = fee_rate(asset) * p * (1 - p) * sz if k in tk else 0.0
        out.append((ts, ACT_REC.pack(lus, 0, ts, ASSETS.index(asset), tf, epoch, tok, sd, p, sz, fee, w, tx)))
    return out


def write(root, recs):
    by = {}
    for ts, b in recs:
        by.setdefault(time.strftime("%Y-%m-%d/act-%H.bin", time.gmtime(ts)), []).append(b)
    for rel, bs in by.items():
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("ab") as h:
            h.write(b"".join(bs))
    return sum(len(v) for v in by.values())


def windows(t0, t1):
    """(asset, tf, epoch) for every window that ends in (t0, t1]."""
    out = []
    for tf in (5, 15):
        s = tf * 60
        e = (int(t0) // s + 1) * s  # first end > t0
        while e <= t1:
            out += [(a, tf, e - s) for a in ASSETS]
            e += s
    return sorted(out, key=lambda x: x[2] + x[1] * 60)


def do_market(root, a, tf, ep):
    m = get(GAMMA + f"{a}-updown-{tf}m-{ep}")
    if not m:
        return -1
    cid = m[0].get("conditionId")
    all_t = trades(cid, False)
    taker_t = trades(cid, True)
    return write(root, rows(a, tf, ep, all_t, taker_t, time.time_ns() // 1000))


def loop(root, t_from, t_to=None):
    done_f = root / ".act_poll_done"
    done = set(done_f.read_text().split()) if done_f.exists() else set()
    n_rows = n_mk = miss = 0
    last_log = time.time()
    while True:
        hi = (t_to if t_to else time.time()) - LAG_S
        for a, tf, ep in windows(t_from, hi):
            sl = f"{a}-{tf}-{ep}"
            if sl in done:
                continue
            try:
                n = do_market(root, a, tf, ep)
            except Exception as e:  # noqa: BLE001
                print("err", sl, repr(e)[:160], flush=True)
                continue
            miss += n < 0
            n_rows += max(n, 0)
            n_mk += 1
            done.add(sl)
            with done_f.open("a") as f:
                f.write(sl + "\n")
            if time.time() - last_log > 60:
                print(f"act-poll rows={n_rows} markets={n_mk} missing={miss} at={time.strftime('%F %T', time.gmtime(ep))}",
                      flush=True)
                last_log = time.time()
        if t_to:
            print(f"backfill done rows={n_rows} markets={n_mk} missing={miss}", flush=True)
            return
        t_from = max(t_from, time.time() - LOOKBACK_S)
        time.sleep(30)


def iso(s):
    return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "backfill", "check"])
    ap.add_argument("--out", type=Path, default=Path.home() / "shadow-rec")
    ap.add_argument("--since", type=iso)
    ap.add_argument("--until", type=iso)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    os.nice(5)
    if a.cmd == "check":
        ep = (int(time.time()) // 300 - 2) * 300
        m = get(GAMMA + f"btc-updown-5m-{ep}")
        cid = m[0]["conditionId"] if m else None
        al, tk = (trades(cid, False), trades(cid, True)) if cid else ([], [])
        r = rows("btc", 5, ep, al, tk, 0)
        print(f"btc-updown-5m-{ep} condition={cid} all={len(al)} taker={len(tk)} rows={len(r)} "
              f"wallets={len({t.get('proxy_wallet') for t in al})} sample={json.dumps(al[:1])[:400]}")
    elif a.cmd == "run":
        loop(a.out, time.time() - LOOKBACK_S)
    else:
        loop(a.out, a.since, a.until or time.time())
