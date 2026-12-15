"""Part 0 wrapper: run the frozen R3T evaluator (~/rd3-tail/r3t/rd3_eval.py, branch research/rd3-tail, unchanged) for one
day with settlement winners = the shared cache (read-only) plus cache/winners.csv (Gamma; the shared cache stops at
2026-12-04). Uses the evaluator's own `winners=` argument; no rule, parameter or code of the evaluator is changed.
Usage: PYTHONDONTWRITEBYTECODE=1 python nex/r3t_run.py 2026-12-09 [OUTDIR]
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path.home() / "rd3-tail" / "r3t"))
sys.path.insert(1, str(HERE))
sys.path.append(str(Path.home() / "rd3-tail"))  # as the registered command: PYTHONPATH = the rd3-tail root (act_rec)
import dsim as d  # the frozen copy in ~/rd3-tail/r3t  # noqa: E402
import rd3_eval  # noqa: E402
from winners import load  # noqa: E402

W = dict(d.winners())
n0 = len(W)
W.update(load(HERE.parent / "cache" / "winners.csv"))
print(f"winners: shared cache {n0}, with ours {len(W)}", flush=True)
if len(sys.argv) > 2:  # R3TN: write somewhere other than ~/r3t-out
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    sys.exit(rd3_eval.run(sys.argv[1], out=out, winners=W))
sys.exit(rd3_eval.run(sys.argv[1], winners=W))
