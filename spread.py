"""N grids spread evenly over all 42 numbers: the best chance that at least one grid gets 3+.

Every number is used equally often (the extra uses go to the least popular numbers), any two grids
share as few numbers as possible, and no obvious patterns. Among many such sets, the one with the
highest exact chance of a 3+ (counted over all 5,245,786 draws) is kept.
This does not change any single grid's odds or the average winnings.

Usage: python spread.py 15 [--tries 12] [--seed S] [--save]
"""
import argparse
import json
import random
from collections import Counter
from datetime import datetime
from itertools import combinations
from pathlib import Path

import numpy as np

import lotto_lib as L
from generate import pattern_free
from video_method import all_combos


def build(n, pop, rng, max_overlap):
    """One spread set, or None when the random construction gets stuck."""
    base, extra = divmod(n * 6, 42)
    left = {x: base for x in L.NUMS}
    for x in sorted(pop, key=pop.get)[:extra]:
        left[x] += 1
    grids = []
    for _ in range(n):
        for _ in range(400):
            order = sorted((x for x in left if left[x]), key=lambda x: (-left[x], rng.random()))
            need = [x for x in order if left[x] >= n - len(grids)]  # must be used in every grid left
            pick = need[:6] + rng.sample([x for x in order[:20] if x not in need], max(0, 6 - len(need))) \
                if len(order) >= 6 and len([x for x in order[:20] if x not in need]) >= 6 - len(need) else []
            g = sorted(pick)
            if len(g) == 6 and pattern_free(g) and all(len(set(g) & set(h)) <= max_overlap for h in grids):
                break
        else:
            return None
        grids.append(g)
        for x in g:
            left[x] -= 1
    return grids


def chance(grids, c, k=3):
    hit = np.zeros(len(c), bool)
    for g in grids:
        lut = np.zeros(43, np.int8)
        lut[g] = 1
        hit |= lut[c].sum(1) >= k
    return hit.mean()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("n", type=int)
    ap.add_argument("--tries", type=int, default=12)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--save", action="store_true")
    a = ap.parse_args()
    draws = L.load_draws()
    pop, _ = L.popularity_model(draws)
    rng, c, sets = random.Random(a.seed), all_combos(), []
    for overlap in (1, 2, 3):
        for _ in range(3000):
            if len(sets) >= a.tries:
                break
            s = build(a.n, pop, rng, overlap)
            if s:
                sets.append(s)
        if sets:
            break
    if not sets:
        raise SystemExit("Couldn't build a spread set.")
    best = max(sets, key=lambda s: chance(s, c))
    use = Counter(x for g in best for x in g)
    nxt = draws[-1]["draw"] + 1
    for i, g in enumerate(best, 1):
        print(f"{i:2d}. " + " ".join(f"{x:2d}" for x in g))
    shared = max((len(set(x) & set(y)) for x, y in combinations(best, 2)), default=0)
    print(f"Draw {nxt}: {len(use)}/42 numbers, each used {min(use.values())}-{max(use.values())} times, "
          f"max {shared} shared between two grids; {len(sets)} sets compared")
    for k in (3, 4, 5):
        print(f"At least one grid with {k}+: {100 * chance(best, c, k):.3f}%")
    if a.save:
        out = Path(__file__).parent / "plays" / f"draw_{nxt}.json"
        if out.exists() and json.loads(out.read_text()).get("purchased"):
            raise SystemExit(f"{out.name} is already purchased - not overwriting it.")
        out.write_text(json.dumps({
            "draw": nxt, "created": datetime.now().isoformat(timespec="seconds"), "strategy": "spread",
            "price_per_grid": 100000, "zeed": False, "purchased": False, "grids": best}, indent=1))
        print(f"saved -> {out}")


if __name__ == "__main__":
    main()
