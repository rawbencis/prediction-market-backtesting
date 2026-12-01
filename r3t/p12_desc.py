"""R3T Part 1 descriptive lines and Part 2 late-tail cut of the registered R-D3 rows (frozen/R3T_plan.json part2).
Descriptive only; changes nothing in the R-D3 verdict. Reads ~/rd3-res/rd3-DAY.csv of the counted days once.
Usage: python r3t/p12_desc.py OUT_DIR
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rstats import bucket, cluster_stats, day_boot, fmt  # noqa: E402

PLAN = json.load(open(Path(__file__).resolve().parents[1] / "frozen" / "R3T_plan.json"))
DAYS = PLAN["days"]["counted"]
H1 = set(d for d in DAYS if d <= PLAN["days"]["halves"][0][1])
SWITCH_MS = int(pd.Timestamp("2026-11-21T00:03:00Z").value // 10**6)
import os
RES = Path(os.environ.get("R3T_RES", Path.home() / "rd3-res"))


def load():
    fr = []
    for d in DAYS:
        x = pd.read_csv(RES / f"rd3-{d}.csv")
        x["day"] = d
        fr.append(x)
    x = pd.concat(fr, ignore_index=True)
    for c in ("pnl_c", "mo2s_c", "fee_c", "px"):
        x[c] = pd.to_numeric(x[c], errors="coerce")
    true = np.where(x["match"] >= SWITCH_MS, x["fee_c"] * 5 / 7, x["fee_c"])
    x["fee_t"] = true
    x["pnl_t"] = x["pnl_c"] + x["fee_c"] - x["fee_t"]
    x["mo2_t"] = x["mo2s_c"] + x["fee_c"] - x["fee_t"]
    x["slip"] = (x["px"] - x["seen_ask"]) / 100.0
    return x


def filled(x):
    return x[(x["filled"] == 1) & x["pnl_c"].notna()]


def part1(x, out):
    L = ["### Part 1 descriptive lines (src = fut; do not change the verdict)", ""]
    L.append("| scenario | attempts | fills | fill rate | net @0.07 | day-boot 90% @0.07 | net @true fee | day-boot 90% @true | window-boot 90% @0.07 | window-boot 90% @true | paid − seen ask ¢ | 2 s markout @true |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for scn in ("dublin", "tokyo", "colo"):
        a = x[(x["src"] == "fut") & (x["scn"] == scn)]
        f = filled(a)
        d7, dt = day_boot(f["pnl_c"], f["day"]), day_boot(f["pnl_t"], f["day"])
        w7, wt = cluster_stats(f["pnl_c"], f["e"]), cluster_stats(f["pnl_t"], f["e"])
        mo = f["mo2_t"].dropna()
        L.append(f"| {scn} | {len(a)} | {len(f)} | {len(f) / max(len(a), 1):.3f} | {fmt(d7['mean'], 3)} | [{fmt(d7['lo'], 3)}, {fmt(d7['hi'], 3)}] | "
                 f"{fmt(dt['mean'], 3)} | [{fmt(dt['lo'], 3)}, {fmt(dt['hi'], 3)}] | [{fmt(w7['lo'], 3)}, {fmt(w7['hi'], 3)}] | "
                 f"[{fmt(wt['lo'], 3)}, {fmt(wt['hi'], 3)}] | {fmt(f['slip'].mean(), 3)} | {fmt(mo.mean(), 3)} (n {len(mo)}) |")
    L += ["", "Split by seconds left (dublin, fut):", "",
          "| seconds left | attempts | fills | fill rate | net @0.07 | net @true | window-boot 90% @true | paid − seen ¢ | 2 s markout @true |",
          "|---|---|---|---|---|---|---|---|---|"]
    a0 = x[(x["src"] == "fut") & (x["scn"] == "dublin")]
    for tl in ("30-120", "120-300"):
        a = a0[a0["tl"] == tl]
        f = filled(a)
        wt = cluster_stats(f["pnl_t"], f["e"])
        L.append(f"| {tl} | {len(a)} | {len(f)} | {len(f) / max(len(a), 1):.3f} | {fmt(f['pnl_c'].mean(), 3)} | {fmt(f['pnl_t'].mean(), 3)} | "
                 f"[{fmt(wt['lo'], 3)}, {fmt(wt['hi'], 3)}] | {fmt(f['slip'].mean(), 3)} | {fmt(f['mo2_t'].mean(), 3)} |")
    f = filled(a0)
    L += ["", f"Filled dublin/fut rows without a winner (excluded, as in the aggregator): {int(((a0['filled'] == 1) & a0['pnl_c'].isna()).sum())}.",
          f"Fills before / after the fee switch (match < / ≥ 2026-11-21 00:03 UTC): {int((f['match'] < SWITCH_MS).sum())} / {int((f['match'] >= SWITCH_MS).sum())}.",
          f"Days positive (dublin, @0.07 / @true): {int((f.groupby('day')['pnl_c'].sum() > 0).sum())} / {int((f.groupby('day')['pnl_t'].sum() > 0).sum())} of {f['day'].nunique()}.", ""]
    out.extend(L)


def part2(x, out):
    P = PLAN["part2"]
    TB, AB = P["seconds_left_buckets"], P["seen_ask_buckets_cents"]
    x = x[x["src"] == "fut"].copy()
    x["tb"] = bucket(x["left_s"], TB)
    x["ab"] = bucket(x["seen_ask"] / 100.0, AB)
    L = ["### Part 2. Late-tail cut of the registered rows (src = fut; descriptive)", "",
         "Net, interval, ROI, markout, days and halves at the true fee. Halves: 11-15..21 / 11-22..29. Tail cells marked ★.", "",
         "| cell (s left × seen ask ¢) | attempts | fills | fill rate | paid − seen ¢ | net @0.07 | net @true | 90% window-boot | ROI/$ | 2 s markout | days + | half 1 (n) | half 2 (n) | tokyo fills / net |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    rows = []
    for ti, (t0, t1) in enumerate(TB):
        for ai, (a0, a1) in enumerate(AB):
            a = x[(x["scn"] == "dublin") & (x["tb"] == ti) & (x["ab"] == ai)]
            f = filled(a)
            st = cluster_stats(f["pnl_t"], f["e"], f["px"] / 100)
            roi = f["pnl_t"].sum() / max((f["px"] / 100 + f["fee_t"]).sum(), 1e-9) if len(f) else np.nan
            dp = (f.groupby("day")["pnl_t"].sum() > 0)
            h1, h2 = f[f["day"].isin(H1)], f[~f["day"].isin(H1)]
            tk = filled(x[(x["scn"] == "tokyo") & (x["tb"] == ti) & (x["ab"] == ai)])
            star = " ★" if [f"{t0}-{t1}", f"{a0}-{a1}"] in P["tail_cells"] else ""
            L.append(f"| {t0}–{t1} × {a0}–{a1}{star} | {len(a)} | {len(f)} | {len(f) / max(len(a), 1):.3f} | {fmt(f['slip'].mean())} | "
                     f"{fmt(f['pnl_c'].mean())} | {fmt(st['mean'])} | [{fmt(st['lo'])}, {fmt(st['hi'])}] | {fmt(100 * roi, 1)}% | "
                     f"{fmt(f['mo2_t'].mean())} | {int(dp.sum())}/{len(dp)} | {fmt(h1['pnl_t'].mean())} ({len(h1)}) | "
                     f"{fmt(h2['pnl_t'].mean())} ({len(h2)}) | {len(tk)} / {fmt(tk['pnl_t'].mean())} |")
            rows.append(dict(cell=f"{t0}-{t1}x{a0}-{a1}", attempts=len(a), fills=len(f), net7=f["pnl_c"].mean(), net_t=st["mean"],
                             lo=st["lo"], hi=st["hi"], se=st["se"]))
    out.extend(L + [""])
    return rows


def main():
    od = Path(sys.argv[1])
    od.mkdir(parents=True, exist_ok=True)
    x = load()
    out = [f"Rows read: {len(x)} from {len(DAYS)} counted days ({DAYS[0]} .. {DAYS[-1]}, 11-24 excluded).", ""]
    part1(x, out)
    rows = part2(x, out)
    # control target for Part 3: dublin/fut per-day fills and net sums at 0.07
    a = x[(x["src"] == "fut") & (x["scn"] == "dublin")]
    f = filled(a)
    g = a.groupby("day").agg(attempts=("filled", "size"), fills=("filled", "sum"))
    g["fills_w"] = f.groupby("day").size()
    g["net_sum"] = f.groupby("day")["pnl_c"].sum()
    g.to_csv(od / "p1_control_target.csv")
    pd.DataFrame(rows).to_csv(od / "p2_cells.csv", index=False)
    txt = "\n".join(out)
    (od / "p12.md").write_text(txt)
    print(txt)


if __name__ == "__main__":
    main()
