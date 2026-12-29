"""Recheck a saved play against what the serious lottery books agree on: cover, no doubles, unpopular tickets.

Usage: python recheck.py plays/draw_2480.json [more files]
"""
import bisect, json, math, random, sys
from itertools import combinations
import lotto_lib as L
from generate import pattern_free
from spread import chance
from video_method import all_combos

D = L.load_draws()
pop, _ = L.popularity_model(D)
rng = random.Random(1)
ref = sorted(L.grid_popularity(rng.sample(L.NUMS, 6), pop) for _ in range(50000))
C = all_combos()
for f in sys.argv[1:]:
    G = json.load(open(f))["grids"]
    print(f"\n{f}")
    pay = []
    for g in G:
        s = L.grid_popularity(g, pop)
        pay.append(math.exp(-s / 2))  # the model sums the log of two tiers, so half of it per tier
        best = max(len(set(g) & set(d["main"])) for d in D)
        print(f"{str(g):28s} more popular than {100 * bisect.bisect_left(ref, s) / len(ref):3.0f}% of tickets, shared-prize size x{pay[-1]:.2f}, "
              f"over 31: {sum(x > 31 for x in g)}, pattern-free: {pattern_free(g)}, best past match: {best}")
    print(f"numbers used {len({x for g in G for x in g})}/42, most shared by two tickets "
          f"{max(len(set(a) & set(b)) for a, b in combinations(G, 2))}, any prize {100 * chance(G, C):.2f}%, "
          f"average shared-prize size x{sum(pay) / len(pay):.3f}")
