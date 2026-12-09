"""Up/down census from the public Data API (replaces act_rec.py rec, whose RTDS activity stream stopped
carrying crypto up/down trades when the V2 markets started, 2026-12-01 19:00 UTC).

After each 5m/15m window of btc/eth/sol/xrp/doge closes (+ LAG_S), fetch all its fills from
data-api /v2/trades (taker_only=false, then taker_only=true to mark the taker rows) and append ACT_REC rows to
OUT/YYYY-MM-DD/act-HH.bin by trade time. Same file format as act_rec.py, so act_rec.py top/pnl/profile/fills work.
Differences: env ms = 0 (no stream latency); fee = rate*p*(1-p)*size on taker rows, 0 on maker rows
(rate 0.05 BTC, 0.01 others, as since 2026-11-21); tx hash dedup per market. Local-receipt latency is meaningless for
these rows (x = 0): stream-delay code must use rows with x > 0 only.
One writer per output dir (flock): stop the service before a backfill, or backfill only ranges the service never reaches.
Each market is appended under a journal (.act_poll_done: P/D lines); a crash mid-write is rolled back at the next start.

  python3 act_poll.py run  --out ~/shadow-rec [--since 2026-12-01T19:00]   (systemd: updown-act-poll; --since backfills
                                                                  first, oldest window first, then follows live)
  python3 act_poll.py check                                      (last closed BTC 5m window: fills, takers, wallets; writes nothing)
  python3 act_poll.py backfill --out ~/shadow-rec --since 2026-12-01T19:00 [--until 2026-12-09T19:00]
Read-only, no keys. ~2 requests/s max.
"""

import argparse
import calendar
import fcntl
import json
import os
import sys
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
    h = h[2:] if h.startswith("0x") else h
    if not h.strip("0"):
        return None
    try:
        return bytes.fromhex(h)[:n].ljust(n, b"\0")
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


def group(recs):
    by = {}
    for ts, b in recs:
        by.setdefault(time.strftime("%Y-%m-%d/act-%H.bin", time.gmtime(ts)), []).append(b)
    return by


def commit(root, sl, by):
    """Append one market's rows. Journal: 'P slug file:size ...' before the append, 'D slug' after.
    A 'P' without 'D' (crash mid-write) is rolled back by recover() before anything else runs."""
    sizes = []
    for rel in by:
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        sizes.append(f"{rel}:{f.stat().st_size if f.exists() else 0}")
    journal(root, "P " + sl + " " + " ".join(sizes))
    for rel, bs in by.items():
        with (root / rel).open("ab") as h:
            h.write(b"".join(bs))
            h.flush()
            os.fsync(h.fileno())
    journal(root, "D " + sl)
    return sum(len(v) for v in by.values())


def journal(root, line):
    with (root / ".act_poll_done").open("a") as f:
        f.write(line + "\n")
        f.flush()
        os.fsync(f.fileno())


def load(root):
    """Completed slugs; truncate files of any market that was pending at a crash and mark it not done."""
    f = root / ".act_poll_done"
    done, pend = set(), {}
    for ln in f.read_text().splitlines() if f.exists() else ():
        parts = ln.split()
        if len(parts) >= 2 and parts[0] == "D":
            done.add(parts[1])
            pend.pop(parts[1], None)
        elif len(parts) >= 2 and parts[0] == "P":
            pend[parts[1]] = parts[2:]
        elif len(parts) == 1:  # legacy line
            done.add(parts[0])
    for sl, fs in pend.items():
        for x in fs:
            rel, size = x.rsplit(":", 1)
            g = root / rel
            if g.exists() and g.stat().st_size > int(size):
                os.truncate(g, int(size))
        journal(root, "R " + sl)
    return done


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


def market(slug):
    """Gamma hides closed markets unless closed=true is passed; try that first (every window we poll has ended)."""
    return get(GAMMA + slug + "&closed=true") or get(GAMMA + slug)


def fetch(a, tf, ep):
    m = market(f"{a}-updown-{tf}m-{ep}")
    if not m:
        return None
    cid = m[0].get("conditionId")
    return group(rows(a, tf, ep, trades(cid, False), trades(cid, True), time.time_ns() // 1000))


def loop(root, t_from, t_to=None):
    lock = open(root / ".act_poll.lock", "w")
    try:  # single writer per output dir: run and backfill must not overlap
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit("another act_poll writes to " + str(root) + "; stop it first (systemctl stop updown-act-poll)")
    done = load(root)
    n_rows = n_mk = miss = 0
    failed = []
    last_log = time.time()
    while True:
        hi = time.time() - LAG_S if not t_to else min(t_to, time.time() - LAG_S)
        for a, tf, ep in windows(t_from, hi):
            sl = f"{a}-{tf}-{ep}"
            if sl in done:
                continue
            try:
                by = fetch(a, tf, ep)
                if by is None:  # not on Gamma (yet): retry on the next pass, never marked done
                    miss += 1
                    failed.append(sl)
                    continue
                else:
                    n_rows += commit(root, sl, by)
            except Exception as e:  # noqa: BLE001
                print("err", sl, repr(e)[:160], flush=True)
                failed.append(sl)
                continue
            n_mk += 1
            done.add(sl)
            if time.time() - last_log > 60:
                print(f"act-poll rows={n_rows} markets={n_mk} missing={miss} at={time.strftime('%F %T', time.gmtime(ep))}",
                      flush=True)
                last_log = time.time()
        if t_to:
            print(f"backfill done rows={n_rows} markets={n_mk} missing={miss} failed={len(failed)}", flush=True)
            if failed:
                print("failed:", " ".join(failed), flush=True)
                sys.exit("backfill incomplete: rerun the same command (done markets are skipped)")
            return
        failed.clear()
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
        sl = f"btc-updown-5m-{ep}"
        print("gamma closed=true:", len(get(GAMMA + sl + "&closed=true")), " plain:", len(get(GAMMA + sl)))
        m = market(sl)
        cid = m[0]["conditionId"] if m else None
        al, tk = (trades(cid, False), trades(cid, True)) if cid else ([], [])
        r = rows("btc", 5, ep, al, tk, 0)
        print(f"btc-updown-5m-{ep} condition={cid} all={len(al)} taker={len(tk)} rows={len(r)} "
              f"wallets={len({t.get('proxy_wallet') for t in al})} sample={json.dumps(al[:1])[:400]}")
    elif a.cmd == "run":
        loop(a.out, a.since or time.time() - LOOKBACK_S)
    else:
        loop(a.out, a.since, a.until or time.time())
