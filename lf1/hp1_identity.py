"""HP1 step 1: identity check on history (no closed data).

For every hour T with 2026-10-27 <= T and T + 3600 <= 2026-11-28 00:00: the 1h window [T, T+60m) and the 15m window
[T+45m, T+60m), BTC and ETH. Public events API (metadata start_price / settlement_price, order book outcome; <= 1 req/1.2 s)
-> lf1/cache/events_<tag>.jsonl. Checks: same settlement price; outcome = (end >= start); Up(lo) + Down(hi) pays >= 1.
Cross-check on recorded Chainlink candles (~/lighter-data lc, 11-11..11-27): start/end = candle close at ts = T, T+2700, T+3600.
python3 lf1/hp1_identity.py [--no-fetch]  -> lf1/out/hp1/identity.csv, identity.json
"""
import json, sys, time, urllib.request, urllib.error
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import OUT, days, hour, Chainlink, guard  # noqa: E402

REST = "https://mainnet.zklighter.elliot.ai/api/v1/"
CACHE = Path(__file__).resolve().parent / "cache"
END = 1795824000            # 2026-11-28 00:00 UTC: nothing starting at/after is kept
H0 = 1793059200             # 2026-10-27 00:00 UTC
last = [0.0]


def get(path):
    for k in range(5):
        dt = time.time() - last[0]
        if dt < 1.2:
            time.sleep(1.2 - dt)
        last[0] = time.time()
        try:
            req = urllib.request.Request(REST + path, headers={"User-Agent": "lf1-research"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            print("retry", path, repr(e)[:100], flush=True)
            time.sleep(5 * (k + 1))
    raise RuntimeError(path)


def pull(tag):
    f = CACHE / f"events_{tag}.jsonl"
    if f.exists():
        return [json.loads(l) for l in f.read_text().splitlines()]
    out, cur = [], None
    while True:
        d = get(f"events?active=false&tag={tag}&sort=start_at&order=asc&limit=100" + (f"&cursor={cur}" if cur else ""))
        evs = d.get("events") or []
        for e in evs:
            s0 = e["start_at"] // 1000
            if s0 >= END:
                continue
            ob = e["order_books"][0]
            md = e.get("metadata") or {}
            out.append(dict(tag=tag, start=s0, end=e["end_at"] // 1000, market_id=ob["market_id"], status=ob.get("status"),
                            outcome=ob.get("outcome"), start_price=md.get("start_price"), settlement_price=md.get("settlement_price"),
                            feed_id=md.get("feed_id")))
        cur = d.get("next_cursor")
        if not evs or not cur or evs[-1]["start_at"] // 1000 >= END:
            break
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text("".join(json.dumps(x) + "\n" for x in out))
    print(tag, len(out), flush=True)
    return out


def main():
    ev = {}
    for a in ("btc", "eth"):
        for tf in ("1h", "15m"):
            for x in pull(f"{a}-updown-{tf}"):
                ev[(a, tf, x["start"])] = x
    # recorded candles for the cross-check (11-11..11-27, open data)
    px = {}
    for d in days("2026-11-11", "2026-11-27"):
        guard(d)
        cl = Chainlink(np.concatenate([hour(d, h, "lc") for h in range(24)]))
        for a in (0, 1):
            for t, c in cl.s[a]["by_ts"].items():
                px[(("btc", "eth")[a], t)] = c
    rows = []
    for a in ("btc", "eth"):
        for T in range(H0, END - 3599, 3600):
            h1, m15 = ev.get((a, "1h", T)), ev.get((a, "15m", T + 2700))
            r = dict(asset=a, T=T, utc=pd.to_datetime(T, unit="s"), has_1h=h1 is not None, has_15m=m15 is not None)
            if h1 is None or m15 is None:
                rows.append(r)
                continue
            ok = all(x["outcome"] in (1, 2) and x["start_price"] and x["settlement_price"] for x in (h1, m15))
            r["settled"] = ok
            if not ok:
                rows.append(r)
                continue
            K1, K2 = float(h1["start_price"]), float(m15["start_price"])
            S1, S2 = float(h1["settlement_price"]), float(m15["settlement_price"])
            up1, up2 = h1["outcome"] == 2, m15["outcome"] == 2
            same_feed = h1["feed_id"] == m15["feed_id"]
            lo_is_1h = K1 <= K2
            up_lo = up1 if lo_is_1h else up2
            dn_hi = (not up2) if lo_is_1h else (not up1)
            pay = int(up_lo) + int(dn_hi)
            opp = int(not up_lo) + int(not dn_hi)          # Down(lo) + Up(hi)
            r.update(K1=K1, K2=K2, S1=S1, S2=S2, same_S=S1 == S2, same_feed=same_feed, up1=up1, up2=up2,
                     out1_consistent=up1 == (S1 >= K1), out2_consistent=up2 == (S2 >= K2), lo="1h" if lo_is_1h else "15m",
                     between=min(K1, K2) <= S1 < max(K1, K2), pair_pays=pay, opposite_pays=opp, strike_gap_bp=abs(K2 / K1 - 1) * 1e4,
                     c_K1=px.get((a, T)), c_K2=px.get((a, T + 2700)), c_S=px.get((a, T + 3600)))
            rows.append(r)
    df = pd.DataFrame(rows)
    o = OUT / "hp1"
    o.mkdir(parents=True, exist_ok=True)
    df.to_csv(o / "identity.csv", index=False)
    s = df[df.settled == True]  # noqa: E712
    rel = lambda x, y: (np.abs(x / y - 1) * 1e4)
    cc = s[s.c_K1.notna() & s.c_K2.notna() & s.c_S.notna()]
    summ = dict(hours=int(len(df) // 2), asset_hours=len(df), missing_1h=int((~df.has_1h).sum()), missing_15m=int((~df.has_15m).sum()),
                unsettled_or_no_price=int((df.settled == False).sum()), checked=len(s),  # noqa: E712
                same_settlement_price=int(s.same_S.sum()), same_feed=int(s.same_feed.sum()),
                outcome_1h_consistent=int(s.out1_consistent.sum()), outcome_15m_consistent=int(s.out2_consistent.sum()),
                pair_pays_ge_1=int((s.pair_pays >= 1).sum()), pair_pays_2=int((s.pair_pays == 2).sum()),
                pair_pays_0=int((s.pair_pays == 0).sum()), between_share=float(s.between.mean()),
                strike_gap_bp_median=float(s.strike_gap_bp.median()), strike_gap_bp_p90=float(s.strike_gap_bp.quantile(.9)),
                equal_strikes=int((s.K1 == s.K2).sum()),
                candle_crosscheck=dict(hours=len(cc), K1_max_bp=float(rel(cc.c_K1, cc.K1).max()) if len(cc) else None,
                                       K2_max_bp=float(rel(cc.c_K2, cc.K2).max()) if len(cc) else None,
                                       S_max_bp=float(rel(cc.c_S, cc.S1).max()) if len(cc) else None,
                                       exact_K1=int((cc.c_K1 == cc.K1).sum()), exact_K2=int((cc.c_K2 == cc.K2).sum()),
                                       exact_S=int((cc.c_S == cc.S1).sum())))
    bad = lambda c: ~s[c].astype(bool)
    exc = s[(s.pair_pays < 1) | bad("same_S") | bad("out1_consistent") | bad("out2_consistent") | bad("same_feed")]
    summ["exceptions"] = len(exc)
    json.dump(summ, open(o / "identity.json", "w"), indent=1, default=str)
    print(json.dumps(summ, indent=1, default=str))
    if len(exc):
        print("EXCEPTIONS:")
        print(exc.to_string())


if __name__ == "__main__":
    main()
