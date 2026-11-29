"""TL1H dev pick: combine the three dev grids (trigger sets any / in-trigger gate <=4c / <=2c), keep each set's
spread filter 'any', apply the frozen stop and pick rules, write frozen/TL1H_pick.json (or TL1H_closed.json).
python3 tl1/tl1h_pick.py COMMIT"""
import json, sys
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
sets = {"records_1h": "dev1h", "records_g4_1h": "dev1h_g4", "records_g2_1h": "dev1h_g2"}
g = pd.concat([pd.read_csv(HERE / "out" / t / "grid.csv").assign(records=r) for r, t in sets.items()], ignore_index=True)
g = g[g.spread == "any"]
el = g[g.fills >= 150]
out = {"cells": len(g), "cells_ge150": len(el), "cells_ge150_net_ge1": int((el.net_c >= 1).sum()), "code_commit": sys.argv[1]}
if out["cells_ge150_net_ge1"] == 0:
    out["verdict"] = "CLOSED by the stop rule: no cell with >= 150 dev fills nets >= +1.0 c/share; holdout not opened"
else:
    b = el.sort_values(["lo", "fills"], ascending=[False, False]).iloc[0]
    out["records"] = b.records
    out["cell"] = {k: b[k] for k in ("levels", "time", "spread", "bias", "scope")}
    out["dev"] = {k: float(b[k]) for k in ("fills", "net_c", "lo", "hi")}
    out["D_ms"] = 300
name = "TL1H_pick.json" if "cell" in out else "TL1H_closed.json"   # the holdout guards unlock only on TL1H_pick.json
json.dump(out, open(HERE.parent / "frozen" / name, "w"), indent=1, default=str)
print(json.dumps(out, indent=1, default=str))
