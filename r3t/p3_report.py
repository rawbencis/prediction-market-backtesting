"""R3T Part 3 report (frozen/R3T_plan.json part3 + freeze_rule) from ~/r3t-out/r3t-DAY.csv.
Usage: python r3t/p3_report.py [--days D1,D2,...] [--pick frozen/R3T_pick.json] [--out FILE]
  default: the plan's counted days, control check against ~/r3t-out/p1_control_target.csv, full grid, freeze rule.
  with --pick and --days: holdout evaluation of the frozen cells only (no control, no grid).
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rstats import bucket, cluster_stats, fmt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PLAN = json.load(open(ROOT / "frozen" / "R3T_plan.json"))
P3 = PLAN["part3"]
OUT = Path.home() / "r3t-out"
TB, AB = P3["seconds_left_buckets"], P3["tail_ask_buckets_cents"]


def load(days):
    fr = []
    for d in days:
        x = pd.read_csv(OUT / f"r3t-{d}.csv")
        x["day"] = d
        fr.append(x)
    x = pd.concat(fr, ignore_index=True)
    for c in ("pnl_c", "gross_c", "fee_c", "px", "mo2g_c", "fee_rate", "pess", "ohio"):
        x[c] = pd.to_numeric(x[c], errors="coerce")
    p = x["px"] / 1e4
    x["fee_t"] = 100 * x["fee_rate"] * p * (1 - p)
    x["net"] = x["gross_c"] - x["fee_t"]
    x["slip"] = (x["px"] - x["seen_ask"]) / 100.0
    x["tb"] = bucket(x["left_s"], TB)
    ab = bucket(x["seen_ask"] / 100.0, AB)
    ctx = (x["seen_ask"] > AB[-1][1] * 100) & (x["seen_ask"] <= 9000)
    x["ab"] = np.where(ab >= 0, ab, np.where(ctx, len(AB), -1))
    return x


def control(x, out):
    t = pd.read_csv(OUT / "p1_control_target.csv").set_index("day")
    c = x[(x["hold"] == 50) & (x["left_s"] >= 30) & (x["seen_ask"] >= 1000) & (x["seen_ask"] <= 9000)]
    f = c[(c["filled"] == 1) & c["pnl_c"].notna()]
    g = pd.DataFrame(dict(attempts=c.groupby("day").size(), fills=f.groupby("day").size(), net_sum=f.groupby("day")["pnl_c"].sum()))
    L = ["### Part 3 control (hold 50, 30–300 s, seen ask 10–90¢, fee 0.07) vs Part 1 `dublin` rows", "",
         "| day | attempts rerun / registered | fills rerun / registered | net sum ¢ rerun / registered |", "|---|---|---|---|"]
    for d in t.index:
        L.append(f"| {d} | {g.attempts.get(d, 0)} / {t.attempts[d]} | {g.fills.get(d, 0)} / {t.fills_w[d]} | {g.net_sum.get(d, 0):.2f} / {t.net_sum[d]:.2f} |")
    F, Ft = g.fills.sum(), t.fills_w.sum()
    N, Nt = g.net_sum.sum() / F, t.net_sum.sum() / Ft
    ok = abs(F / Ft - 1) <= 0.01 and abs(N / Nt - 1) <= 0.01
    L += [f"| **total** | {g.attempts.sum()} / {t.attempts.sum()} | {F} / {Ft} | net {N:+.4f} / {Nt:+.4f} ¢/share |", "",
          f"Control: fills {F / Ft - 1:+.4%}, net {N / Nt - 1:+.4%} → **{'REPRODUCED' if ok else 'NOT REPRODUCED'}** (tolerance 1%).", ""]
    out.extend(L)
    return ok


def cell_stats(a, h1):
    f = a[(a["filled"] == 1) & a["net"].notna()]
    st = cluster_stats(f["net"], f["e"], f["px"] / 100)
    roi = f["net"].sum() / max((f["px"] / 100 + f["fee_t"]).sum(), 1e-9) if len(f) else np.nan
    dp = f.groupby("day")["net"].sum() > 0
    fp = f[f["pess"] == 1]
    return dict(att=len(a), fills=len(f), fr=len(f) / max(len(a), 1), pfr=len(fp) / max(len(a), 1), slip=f["slip"].mean(),
                net=st["mean"], lo=st["lo"], hi=st["hi"], se=st["se"], roi=roi, dpos=int(dp.sum()), dn=len(dp),
                h1=f[f["day"].isin(h1)]["net"].mean(), n1=int(f["day"].isin(h1).sum()),
                h2=f[~f["day"].isin(h1)]["net"].mean(), n2=int((~f["day"].isin(h1)).sum()),
                pess_net=fp["net"].mean(), pess_n=len(fp), mo2=(f["mo2g_c"] - f["fee_t"]).mean())


HDR = ("| cell (s left × seen ask ¢) | attempts | fills | fill rate | pess fill rate | paid − seen ¢ | net ¢/share | 90% window-boot | SE | "
       "2.5 SE | ROI/$ | half 1 (n) | half 2 (n) | days + | net, pess fills (n) | 2 s markout |")


def row(lab, s):
    return (f"| {lab} | {s['att']} | {s['fills']} | {s['fr']:.3f} | {s['pfr']:.3f} | {fmt(s['slip'])} | {fmt(s['net'])} | "
            f"[{fmt(s['lo'])}, {fmt(s['hi'])}] | {fmt(s['se'], 2, False)} | {fmt(2.5 * s['se'], 1, False)} | {fmt(100 * s['roi'], 1)}% | "
            f"{fmt(s['h1'])} ({s['n1']}) | {fmt(s['h2'])} ({s['n2']}) | {s['dpos']}/{s['dn']} | {fmt(s['pess_net'])} ({s['pess_n']}) | {fmt(s['mo2'])} |")


def grid(x, h1, out):
    res = {}
    for hold in P3["holds_ms"] + [P3["sensitivity_hold_ms"]]:
        xs = x[x["hold"] == hold]
        tag = " (sensitivity)" if hold == P3["sensitivity_hold_ms"] else (" (control timing)" if hold == 50 else "")
        L = [f"#### Hold {hold} ms{tag}", "", HDR, "|" + "---|" * 16]
        for ti, (t0, t1) in enumerate(TB):
            for ai in range(len(AB) + 1):
                a = xs[(xs["tb"] == ti) & (xs["ab"] == ai)]
                s = cell_stats(a, h1)
                lab = f"{t0}–{t1} × " + (f"{AB[ai][0]}–{AB[ai][1]}" if ai < len(AB) else "*30–90 (context)*")
                L.append(row(lab, s))
                res[(hold, ti, ai)] = s
        a = xs[(xs["tb"] >= 0) & (xs["ab"] >= 0) & (xs["ab"] < len(AB))]
        L.append(row("**all 16 tail cells**", cell_stats(a, h1)))
        out.extend(L + [""])
    return res


def r_d3_domain(x, h1, out):
    L = ["#### Extra (descriptive): the registered R-D3 domain (30–300 s, 10–90¢) at each hold, census fee", "", HDR.replace("cell (s left × seen ask ¢)", "hold ms"), "|" + "---|" * 16]
    for hold in P3["holds_ms"] + [P3["sensitivity_hold_ms"]]:
        a = x[(x["hold"] == hold) & (x["left_s"] >= 30) & (x["seen_ask"] >= 1000) & (x["seen_ask"] <= 9000)]
        L.append(row(str(hold), cell_stats(a, h1)))
    out.extend(L + [""])


def freeze(res, out):
    R = PLAN["freeze_rule"]
    L = ["### Freeze rule (tail cells, hold 150)", "",
         "| cell | fills ≥ 100 | net ≥ +2 | low > 0 | net @250 > 0 | pess net > 0 | half 1 > 0 | half 2 > 0 | qualifies |", "|---|---|---|---|---|---|---|---|---|"]
    q = []
    for ti, (t0, t1) in enumerate(TB):
        for ai, (a0, a1) in enumerate(AB):
            s, s250 = res[(150, ti, ai)], res[(250, ti, ai)]
            c = [s["fills"] >= 100, s["net"] >= 2.0, s["lo"] > 0, s250["net"] > 0, s["pess_net"] > 0, s["h1"] > 0, s["h2"] > 0]
            c = [bool(v) and not (isinstance(v, float) and np.isnan(v)) for v in c]
            ok = all(c)
            if ok:
                q.append((s["lo"], f"{t0}-{t1}", f"{a0}-{a1}", s, s250))
            yn = lambda b: "yes" if b else "no"  # noqa: E731
            L.append(f"| {t0}–{t1} × {a0}–{a1} | {s['fills']} {yn(c[0])} | {fmt(s['net'])} {yn(c[1])} | {fmt(s['lo'])} {yn(c[2])} | "
                     f"{fmt(s250['net'])} {yn(c[3])} | {fmt(s['pess_net'])} {yn(c[4])} | {fmt(s['h1'])} {yn(c[5])} | {fmt(s['h2'])} {yn(c[6])} | **{yn(ok)}** |")
    q.sort(key=lambda r: -r[0])
    pick = q[: R["max_cells"]]
    L += ["", f"Qualifying cells: {len(q)}; picked (max {R['max_cells']}, by highest bootstrap low): "
          + (", ".join(f"{t} s × {a}¢" for _, t, a, _, _ in pick) if pick else "**none**"), ""]
    out.extend(L)
    return pick


def ohio(x, out):
    xs = x[(x["hold"] == 150) & (x["tb"] >= 0) & (x["ab"] >= 0) & (x["ab"] < len(AB))]
    f = xs[(xs["filled"] == 1) & xs["net"].notna()]
    L = ["### OhioAI on the same token within ±1 s of our simulated match (tail cells, hold 150, census)", "",
         "| cell | fills | with OhioAI | share | net with (n) | net without (n) |", "|---|---|---|---|---|---|"]
    for ti, (t0, t1) in enumerate(TB):
        for ai, (a0, a1) in enumerate(AB):
            c = f[(f["tb"] == ti) & (f["ab"] == ai)]
            w, wo = c[c["ohio"] > 0], c[c["ohio"] == 0]
            L.append(f"| {t0}–{t1} × {a0}–{a1} | {len(c)} | {len(w)} | {len(w) / max(len(c), 1):.3f} | {fmt(w['net'].mean())} ({len(w)}) | {fmt(wo['net'].mean())} ({len(wo)}) |")
    w, wo = f[f["ohio"] > 0], f[f["ohio"] == 0]
    L.append(f"| **all tail cells** | {len(f)} | {len(w)} | {len(w) / max(len(f), 1):.3f} | {fmt(w['net'].mean())} ({len(w)}) | {fmt(wo['net'].mean())} ({len(wo)}) |")
    out.extend(L + [""])


def holdout(days, pickf, out):
    pk = json.load(open(pickf))
    x = load(days)
    h1 = set(days[: len(days) // 2])
    L = [f"### R3T holdout: {days[0]} .. {days[-1]} ({len(days)} days)", ""]
    for c in pk["cells"]:
        (t0, t1), (a0, a1) = c["seconds_left"], c["seen_ask_cents"]
        ti, ai = TB.index([t0, t1]), AB.index([a0, a1])
        s = {h: cell_stats(x[(x["hold"] == h) & (x["tb"] == ti) & (x["ab"] == ai)], h1) for h in (150, 250)}
        ok = s[150]["net"] >= 2.0 and s[150]["lo"] > 0 and s[150]["fills"] >= 100 and s[250]["net"] > 0 and s[150]["pess_net"] > 0
        L += [HDR, "|" + "---|" * 16, row(f"{t0}–{t1} × {a0}–{a1} @150", s[150]), row(f"{t0}–{t1} × {a0}–{a1} @250", s[250]), "",
              f"Holdout verdict for {t0}–{t1} s × {a0}–{a1}¢: **{'PASS' if ok else 'FAIL'}**", ""]
    out.extend(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days")
    ap.add_argument("--pick")
    ap.add_argument("--out", default=str(OUT / "p3.md"))
    a = ap.parse_args()
    out = []
    if a.pick:
        holdout(a.days.split(","), a.pick, out)
    else:
        days = PLAN["days"]["counted"]
        h1 = set(d for d in days if d <= PLAN["days"]["halves"][0][1])
        x = load(days)
        nf = int(x["fee_rate"].isna().sum())
        if not control(x, out):
            out.append("**Control failed: stop and diagnose before reading the grid.**")
            print("\n".join(out))
            Path(a.out).write_text("\n".join(out))
            return
        out += [f"Rows without a census fee rate: {nf}.", ""]
        res = grid(x, h1, out)
        r_d3_domain(x, h1, out)
        pick = freeze(res, out)
        ohio(x, out)
        json.dump([dict(seconds_left=t.split("-"), ask=a_.split("-"), lo=lo) for lo, t, a_, _, _ in pick], open(OUT / "p3_pick_candidates.json", "w"))
    txt = "\n".join(out)
    Path(a.out).write_text(txt)
    print(txt)


if __name__ == "__main__":
    main()
