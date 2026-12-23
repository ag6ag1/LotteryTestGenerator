"""Look for patterns in the whole draw history, and replay every method on past draws.

Part 1  Is the draw fair?  22 tests on all draws:
        - 10 against simulated fair histories of the same length: number bias, bias that lasts,
          Monday vs Thursday, repeats, neighbours, last bonus -> next draw, pairs, numbers coming
          back after long / short absences
        - 12 against the exact shape of all 5,245,786 combinations: odd/even, low/high, sum, runs,
          decades, last digits, spread, lowest, highest, primes, remainders, progressions
Part 2  Walk-forward: for every draw from --start on, each method picks its 2 tickets using only the
        draws before it, and we count the numbers caught. Chance level: 6/7 = 0.857 per ticket.
Part 3  What one ticket is worth for the next draw: the jackpot size matters, the numbers don't.

Usage: python patterns.py [--sims 300] [--start 500] [--jackpot 105e9]   -> reports/patterns.md
"""
from __future__ import annotations

import argparse
import json
import math
import random
import time
from datetime import date
from pathlib import Path

import numpy as np
from scipy import stats

import all_methods as A
import lotto_lib as L
import video_method as V

ROOT = Path(__file__).parent
P6 = 1 / L.TOTAL_COMBOS
P3PLUS = sum(L.p_match(k) for k in range(3, 7))


# ---------------------------------------------------------------- part 1: fair-draw tests
def as_matrix(draws):
    X = np.zeros((1, len(draws), 42), bool)
    for i, d in enumerate(draws):
        X[0, i, [x - 1 for x in d["main"]]] = True
    return X, np.array([[d["bonus"] - 1 for d in draws]])


def fake_histories(rng, k, n):
    """k fair histories of n draws: 6 main numbers + 1 bonus from the other 36."""
    idx = np.argpartition(rng.random((k, n, 42)), 6, axis=2)
    X = np.zeros((k, n, 42), bool)
    np.put_along_axis(X, idx[:, :, :6], True, axis=2)
    return X, idx[:, :, 6]


def history_stats(X, B, half):
    """Statistics of k histories at once. X (k, n, 42) bool, B (k, n) bonus index, half (n,) 0/1."""
    k, n, _ = X.shape
    Xi = X.astype(np.int32)
    out = {}
    for name, part in (("number bias, all draws", Xi), ("number bias, last 500 draws", Xi[:, -500:])):
        c, e = part.sum(1), part.shape[1] * 6 / 42
        out[name] = ((c - e) ** 2 / e).sum(1)
    a = Xi[:, :n // 2].sum(1).astype(float)
    b = Xi[:, n // 2:].sum(1).astype(float)
    a -= a.mean(1, keepdims=True)
    b -= b.mean(1, keepdims=True)
    out["bias that lasts (1st vs 2nd half)"] = (a * b).sum(1) / np.sqrt((a * a).sum(1) * (b * b).sum(1))
    g0, g1 = Xi[:, half == 0].sum(1).astype(float), Xi[:, half == 1].sum(1).astype(float)
    n0, n1 = g0.sum(1, keepdims=True), g1.sum(1, keepdims=True)
    e0, e1 = (g0 + g1) * n0 / (n0 + n1), (g0 + g1) * n1 / (n0 + n1)
    out["Monday vs Thursday numbers"] = ((g0 - e0) ** 2 / e0 + (g1 - e1) ** 2 / e1).sum(1)
    out["repeats from the last draw"] = (X[:, 1:] & X[:, :-1]).sum(2).mean(1) / (36 / 42)
    prev = X[:, :-1]
    nb = np.zeros_like(prev)
    nb[:, :, 1:] |= prev[:, :, :-1]
    nb[:, :, :-1] |= prev[:, :, 1:]
    out["neighbours (+-1) of the last draw"] = (X[:, 1:] & nb).sum((1, 2)) / (nb.sum(2) * 6 / 42).sum(1)
    hit = np.take_along_axis(X[:, 1:], B[:, :-1, None], 2)[:, :, 0]
    out["last bonus in the next draw"] = hit.mean(1) / (6 / 42)
    Xf = X.astype(np.float32)
    P = Xf.transpose(0, 2, 1) @ Xf
    iu = np.triu_indices(42, 1)
    out["pairs that stick together"] = P[:, iu[0], iu[1]].var(1)
    last = np.full((k, 42), -1)
    lh, ln, sh, sn = (np.zeros(k) for _ in range(4))
    for t in range(n):
        if t >= 100:
            s, xt = t - 1 - last, X[:, t]
            m = s >= 13
            ln += m.sum(1)
            lh += (m & xt).sum(1)
            m = s <= 2
            sn += m.sum(1)
            sh += (m & xt).sum(1)
        last[X[:, t]] = t
    out["back after a long absence (13+)"] = lh / ln / (6 / 42)
    out["back after a short absence (0-2)"] = sh / sn / (6 / 42)
    return out


ONE_SIDED = {"number bias, all draws", "number bias, last 500 draws", "bias that lasts (1st vs 2nd half)",
             "Monday vs Thursday numbers", "pairs that stick together"}


def fair_tests(draws, sims, seed=1):
    half = np.array([A.week_half(date.fromisoformat(d["date"])) for d in draws])
    real = {k: float(v[0]) for k, v in history_stats(*as_matrix(draws), half).items()}
    rng, sim = np.random.default_rng(seed), {k: [] for k in real}
    for done in range(0, sims, 50):
        for k, v in history_stats(*fake_histories(rng, min(50, sims - done), len(draws)), half).items():
            sim[k].extend(v.tolist())
    rows = []
    for k, r in real.items():
        s = np.array(sim[k])
        hi, lo = (1 + (s >= r).sum()) / (1 + len(s)), (1 + (s <= r).sum()) / (1 + len(s))
        p = hi if k in ONE_SIDED else min(1.0, 2 * min(hi, lo))
        rows.append((k, r, float(np.median(s)), p))
    return rows


def shape_tests(draws):
    c = V.all_combos()
    fa = V.features(c)
    real = V.features(np.array([sorted(d["main"]) for d in draws]))
    rows = []
    for name in ("odd", "low", "sum", "consec", "max_decade", "last_digits", "spread", "lowest",
                 "highest", "primes", "mod3_max", "ap3"):
        size = int(max(fa[name].max(), real[name].max())) + 1
        p_exact = np.bincount(fa[name], minlength=size) / len(c)
        obs = np.bincount(real[name], minlength=size).astype(float)
        exp = p_exact * len(draws)
        bins_o, bins_e, o, e = [], [], 0.0, 0.0  # merge neighbouring values until 5+ expected
        for oi, ei in zip(obs, exp):
            o, e = o + oi, e + ei
            if e >= 5:
                bins_o.append(o)
                bins_e.append(e)
                o = e = 0.0
        bins_o[-1] += o
        bins_e[-1] += e
        chi = sum((a - b) ** 2 / b for a, b in zip(bins_o, bins_e))
        rows.append((name, chi, len(bins_o) - 1, float(stats.chi2.sf(chi, len(bins_o) - 1))))
    return rows


# ---------------------------------------------------------------- part 2: walk-forward replay
def walk_forward(draws, start):
    names = [n for n in A.ALGOS if n not in A.GRID_SCORING] + ["random (control)"]
    dates = [date.fromisoformat(d["date"]) for d in draws]
    mid = (start + len(draws)) // 2
    res = {n: {"hits": [], "t3": 0, "h1": [], "h2": []} for n in names}
    for t in range(start, len(draws)):
        D = A.Data(draws[:t], target=dates[t])
        drawn = set(draws[t]["main"])
        for n in names:
            if n == "random (control)":
                r = random.Random(t).sample(L.NUMS, 12)
                tickets = [r[:6], r[6:]]
            else:
                tickets = A.ALGOS[n][0](D, 2)
            for g in tickets:
                m = len(drawn & set(g))
                res[n]["hits"].append(m)
                res[n]["t3"] += m >= 3
                res[n]["h1" if t < mid else "h2"].append(m)
    rows = []
    sd = math.sqrt(6 * (6 / 42) * (36 / 42) * (36 / 41))  # hits of one random ticket
    for n, r in res.items():
        h = np.array(r["hits"])
        z = (h.mean() - 6 / 7) / (sd / math.sqrt(len(h)))
        rows.append((n, h.mean(), z, r["t3"] / len(h), np.mean(r["h1"]), np.mean(r["h2"]), len(h)))
    return sorted(rows, key=lambda x: -x[2])


# ---------------------------------------------------------------- part 3: value of a ticket
def ticket_value(draws, jackpots, recent=50):
    p3 = L.p_match(3)
    era = [d for d in draws if d["tiers"].get("5", {}).get("prize") == 400_000][-recent:]
    tickets = np.array([d["tiers"]["5"]["winners"] / p3 for d in era])  # 3-match winners -> sales

    def paid_total(tier):  # what lldj pays out for a tier: prizes above 400,000 minus 20%
        p = tier.get("prize", 0)
        return tier.get("total", 0) * (L.paid(p) / p if p else 1)

    small = np.array([sum(paid_total(d["tiers"].get(t, {})) for t in "2345") for d in era]) / tickets
    lam = float(np.median(tickets)) * P6  # expected other jackpot winners
    share = (1 - math.exp(-lam)) / lam
    won = [d["tiers"]["1"]["total"] for d in draws if d["tiers"].get("5", {}).get("prize") == 400_000
           and d["tiers"].get("1", {}).get("winners", 0) > 0]
    rows = [(j, float(small.mean()) + L.paid(j) * P6 * share) for j in jackpots]
    breakeven = (100_000 - float(small.mean())) / (P6 * share * (1 - L.PRIZE_CUT))
    return rows, float(small.mean()), float(np.median(tickets)), breakeven, won


# ---------------------------------------------------------------- report
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sims", type=int, default=300)
    ap.add_argument("--start", type=int, default=500)
    ap.add_argument("--jackpot", type=float, default=None, help="the next draw's estimated jackpot in LBP")
    a = ap.parse_args()
    draws = L.load_draws()
    t0 = time.time()
    md = [f"# Pattern search and method replay\n\n{len(draws)} draws, #{draws[0]['draw']} ({draws[0]['date']}) "
          f"to #{draws[-1]['draw']} ({draws[-1]['date']}).\n"]

    fair = fair_tests(draws, a.sims)
    shape = shape_tests(draws)
    md.append(f"## 1. Is the draw fair? (p < 0.05 = unusual; about 1 in 20 tests is unusual by luck)\n")
    md.append(f"Against {a.sims} simulated fair histories:\n\n| Test | Real | Fair (median) | p |\n|---|---|---|---|")
    md += [f"| {k} | {r:.3f} | {s:.3f} | {p:.3f} |" for k, r, s, p in fair]
    md.append("\nAgainst the exact shape of all 5,245,786 combinations:\n\n| Shape | chi2 | df | p |\n|---|---|---|---|")
    md += [f"| {k} | {c:.1f} | {df} | {p:.3f} |" for k, c, df, p in shape]
    flagged = [k for k, *_, p in fair if p < 0.05] + [k for k, _, _, p in shape if p < 0.05]
    md.append(f"\nUnusual (p < 0.05): {', '.join(flagged) if flagged else 'none'} out of {len(fair) + len(shape)} tests.\n")
    print("\n".join(md))
    print(f"[part 1 took {time.time() - t0:.0f}s]")

    t1 = time.time()
    wf = walk_forward(draws, a.start)
    z_star = stats.norm.isf(0.025 / len(wf))
    part2 = [f"## 2. Replay: every method's 2 tickets on draws #{draws[a.start]['draw']}-#{draws[-1]['draw']}\n",
             f"Chance: {6 / 7:.3f} numbers caught per ticket, {100 * P3PLUS:.2f}% of tickets with 3+. "
             f"With {len(wf)} methods a real edge needs |z| > {z_star:.2f}.\n",
             "| Method | Caught per ticket | z | Tickets with 3+ | 1st half | 2nd half |", "|---|---|---|---|---|---|"]
    part2 += [f"| {n} | {m:.3f} | {z:+.2f} | {100 * r3:.2f}% | {h1:.3f} | {h2:.3f} |" for n, m, z, r3, h1, h2, _ in wf]
    best = [n for n, _, z, *_ in wf if abs(z) > z_star]
    part2.append(f"\nMethods beyond luck: {', '.join(best) if best else 'none'}.\n")
    (ROOT / "reports" / "replay.json").write_text(json.dumps(  # all_methods.py --max-shared takes turns in this order
        {"last_draw": draws[-1]["draw"], "start": a.start,
         "z": {n: round(z, 3) for n, _, z, *_ in wf if n != "random (control)"}}, indent=1))
    md += part2
    print("\n".join(part2))
    print(f"[part 2 took {time.time() - t1:.0f}s]")

    jp = sorted({100e9, 250e9, 500e9} | ({a.jackpot} if a.jackpot else set()))
    rows, small, tickets, breakeven, won = ticket_value(draws, jp)
    part3 = ["## 3. What one 100,000 LBP ticket is worth (average payback)\n",
             f"Prizes 2-5 pay back {small:,.0f} LBP per ticket on average (last 50 draws, about "
             f"{tickets:,.0f} tickets sold per draw). The jackpot adds its size / 5,245,786, less sharing. "
             f"All counted as paid: prizes above {L.CUT_ABOVE:,} LBP minus {L.PRIZE_CUT:.0%} (seen in the "
             "account history), the 400,000 3-match prize in full.\n",
             "| Jackpot (LBP) | Value of a ticket | Average loss |", "|---|---|---|"]
    part3 += [f"| {j / 1e9:,.0f} billion{' (next draw)' if a.jackpot and j == a.jackpot else ''} | {v:,.0f} | "
              f"{100 * (1 - v / 100_000):.0f}% |" for j, v in rows]
    part3.append(f"\nBreak-even jackpot: about {breakeven / 1e9:,.0f} billion LBP. Jackpots won at the 400,000 "
                 f"3-match prize: {len(won)}, largest {max(won) / 1e9:,.0f} billion, median "
                 f"{np.median(won) / 1e9:,.0f} billion.\n" if won else "")
    md += part3
    print("\n".join(part3))
    (ROOT / "reports" / "patterns.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"saved -> {ROOT / 'reports' / 'patterns.md'}  ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
