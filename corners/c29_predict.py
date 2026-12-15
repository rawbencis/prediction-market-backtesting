"""Part 4 item 4 (prediction check): when the 500 ms move on Binance USD-M first reaches an early threshold (2, 2.5 or 3 bp), does it go on to cross
4 bp, how many ms does firing there gain, how many of the early signals are false, and do the book imbalance and the signed trade flow at that
instant tell the two apart? From cache/rec/bn only (receipt clock of this box). Descriptive, no bar.
Usage: python corners/c29_predict.py
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import c29_signal as cs  # noqa: E402


def auc(score, y):
    o = np.argsort(score)
    r = np.empty(len(score))
    r[o] = np.arange(1, len(score) + 1)
    n1, n0 = y.sum(), (1 - y).sum()
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0) if n1 and n0 else np.nan


def logit_fit(X, y, it=300, lr=0.5):
    w = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ w))
        w -= lr * (X.T @ (p - y) / len(y) + 1e-3 * w)
    return w


def main():
    r = cs.load()
    hours = (r["l"].max() - r["l"].min()) / 3.6e9
    print(f"{hours:.2f} h of recording")
    print("| symbol | early threshold bp | early signals | go on to 4 bp within 1 s (same direction) | 4 bp signals | of them preceded by this early signal | ms gained p25 / p50 / p75 | false early signals per true one | AUC of move-so-far alone | AUC with imbalance and flow (second half, fitted on the first) | precision of the top third by that score |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for s in (0, 1):
        ag = cs.stream(r, 1, s)
        bt = cs.stream(r, 0, s)
        pa = cs.price(ag)
        l = ag["l"]
        big = cs.signals(l, pa, 4.0)
        lb = np.array([l[j] for j, _ in big])
        db = np.array([d for _, d in big])
        q = ag["sa"].astype(float) * np.where(ag["b"] == 1, -1.0, 1.0)  # signed size: + taker buy
        cq = np.concatenate([[0.0], np.cumsum(q)])
        for th in (2.0, 2.5, 3.0):
            ear = cs.signals(l, pa, th)
            if len(ear) < 20:
                continue
            le = np.array([l[j] for j, _ in ear])
            de = np.array([d for _, d in ear])
            y = np.zeros(len(ear))
            gain = []
            used = set()
            for i in range(len(ear)):
                c = np.nonzero((lb >= le[i]) & (lb <= le[i] + 1_000_000) & (db == de[i]))[0]
                if len(c):
                    y[i] = 1
                    if int(c[0]) not in used:
                        used.add(int(c[0]))
                        gain.append((lb[c[0]] - le[i]) / 1000.0)
            # features at the early signal
            j = np.array([k for k, _ in ear])
            i500 = np.searchsorted(l, le - 500_000, "right") - 1
            move = np.abs(np.log(pa[j] / pa[np.maximum(i500, 0)]) * 1e4)
            f100 = (cq[j + 1] - cq[np.searchsorted(l, le - 100_000, "right")]) * de
            f500 = (cq[j + 1] - cq[np.searchsorted(l, le - 500_000, "right")]) * de
            kb = np.searchsorted(bt["l"], le, "right") - 1
            kb = np.maximum(kb, 0)
            imb = (bt["sa"][kb] - bt["sb"][kb]) / np.maximum(bt["sa"][kb] + bt["sb"][kb], 1e-9) * de  # + = more size on the side the move must eat... negative favours the move
            sc = lambda v: (v - v.mean()) / (v.std() + 1e-12)  # noqa: E731
            X = np.column_stack([np.ones(len(y)), sc(move), sc(np.sign(f100) * np.log1p(np.abs(f100))), sc(np.sign(f500) * np.log1p(np.abs(f500))), sc(imb)])
            h = len(y) // 2
            w = logit_fit(X[:h], y[:h])
            score = X[h:] @ w
            a1, a2 = auc(move[h:], y[h:]), auc(score, y[h:])
            top = score >= np.percentile(score, 66.7)
            g = np.array(gain) if gain else np.zeros(1)
            print(f"| {cs.SYM[s]} | {th:g} | {len(ear)} | {y.mean():.0%} | {len(big)} | {len(used) / max(len(big), 1):.0%} | {np.percentile(g, 25):.0f} / {np.percentile(g, 50):.0f} / {np.percentile(g, 75):.0f} | "
                  f"{(1 - y).sum() / max(y.sum(), 1):.1f} | {a1:.2f} | {a2:.2f} | {y[h:][top].mean():.0%} (base {y[h:].mean():.0%}) |")


if __name__ == "__main__":
    main()
