"""Part B.3: pull every trade of settled Lighter BTC/ETH up/down markets (public REST, <= 1 req/s).
1h: every window from series start to 2026-11-28 00:00 (exclusive of windows ending later).
15m: windows with epoch < 2026-11-12 00:00 (11-12..11-27 come from ~/lighter-data, recorded).
-> tl1/cache/hist/markets.csv, trades.jsonl (resumable)."""
import json, time, urllib.request, urllib.error
from pathlib import Path

REST = "https://mainnet.zklighter.elliot.ai/api/v1/"
OUT = Path(__file__).parent / "cache" / "hist"
END_MS = 1795824000_000          # 2026-11-28 00:00: nothing at or after is pulled
M15_END_MS = 1794441600_000      # 2026-11-12 00:00
KEEP = ("trade_id", "type", "market_id", "price", "size", "is_maker_ask", "ask_account_id", "bid_account_id", "timestamp")
last = [0.0]


def get(path):
    for k in range(5):
        dt = time.time() - last[0]
        if dt < 1.2:
            time.sleep(1.2 - dt)
        last[0] = time.time()
        try:
            req = urllib.request.Request(REST + path, headers={"User-Agent": "tl1-research"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            print("retry", path, repr(e)[:120], flush=True)
            time.sleep(5 * (k + 1))
    raise RuntimeError(path)


def markets(tag, end_ms):
    out, cur = [], None
    while True:
        d = get(f"events?active=false&tag={tag}&sort=start_at&order=asc&limit=100" + (f"&cursor={cur}" if cur else ""))
        evs = d.get("events") or []
        for e in evs:
            ob = e["order_books"][0]
            if e["end_at"] <= END_MS and e["start_at"] < end_ms:
                out.append((tag, ob["symbol"], ob["market_id"], e["start_at"] // 1000, e["end_at"] // 1000))
        cur = d.get("next_cursor")
        if not evs or not cur or evs[-1]["start_at"] >= end_ms:
            return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    mf = OUT / "markets.csv"
    if not mf.exists():
        rows = markets("btc-updown-1h", END_MS) + markets("eth-updown-1h", END_MS) + \
               markets("btc-updown-15m", M15_END_MS) + markets("eth-updown-15m", M15_END_MS)
        mf.write_text("tag,symbol,market_id,start_s,end_s\n" + "".join(",".join(map(str, r)) + "\n" for r in rows))
        print("markets", len(rows), flush=True)
    rows = [l.split(",") for l in mf.read_text().splitlines()[1:]]
    done_f = OUT / "done.txt"
    done = set(done_f.read_text().split()) if done_f.exists() else set()
    with (OUT / "trades.jsonl").open("a") as tf, done_f.open("a") as df:
        for i, (tag, sym, mid, s0, s1) in enumerate(rows):
            if mid in done:
                continue
            cur, n = None, 0
            while True:
                d = get(f"trades?market_id={mid}&sort_by=timestamp&limit=100" + (f"&cursor={cur}" if cur else ""))
                T = d.get("trades") or []
                for t in T:
                    tf.write(json.dumps({k: t.get(k) for k in KEEP} | {"tag": tag, "epoch": int(s0)}) + "\n")
                n += len(T)
                cur = d.get("next_cursor")
                if not T or not cur:
                    break
            tf.flush()
            df.write(mid + "\n")
            df.flush()
            if i % 100 == 0:
                print(i, len(rows), sym, n, flush=True)


if __name__ == "__main__":
    main()
