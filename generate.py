"""Generate Loto 6/42 grids for the next draw.

Strategy (the only one that survived testing): you cannot raise the chance of hitting,
but you CAN raise how much you get when you hit, by playing numbers other players avoid
(pari-mutuel tiers 1-4 are split among winners). Grids are also kept pattern-free and
spread out so the 4 grids don't share many numbers.

Usage: python generate.py [n_grids=4] [--seed S] [--max-overlap 1]
"""
import argparse
import random

import lotto_lib as L


def pattern_free(g):
    f = L.features(g)
    gaps = {b - a for a, b in zip(g, g[1:])}
    return (f["consec_pairs"] <= 1 and f["decades"] >= 3 and f["last_digits"] >= 5
            and len(gaps) >= 3)  # no arithmetic progressions / same-ending columns


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("n", nargs="?", type=int, default=4)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--max-overlap", type=int, default=1)
    ap.add_argument("--candidates", type=int, default=300000)
    ap.add_argument("--save", action="store_true", help="save grids to plays/draw_<next>.json")
    a = ap.parse_args()

    draws = L.load_draws()
    pop, n_fit = L.popularity_model(draws)
    rng = random.Random(a.seed)

    # popularity distribution of random grids -> percentile reference
    ref = sorted(L.grid_popularity(rng.sample(L.NUMS, 6), pop) for _ in range(50000))

    def pct(s):
        import bisect
        return 100 * bisect.bisect_left(ref, s) / len(ref)

    cands = set()
    for _ in range(a.candidates):
        g = tuple(sorted(rng.sample(L.NUMS, 6)))
        if pattern_free(g):
            cands.add(g)
    ranked = sorted(cands, key=lambda g: L.grid_popularity(g, pop))

    # greedy pick: least popular first, limit shared numbers between any two grids;
    # add a little randomness among the top candidates so reruns differ
    pool = ranked[:max(4000, a.n * 600)]
    rng.shuffle(pool)
    pool.sort(key=lambda g: L.grid_popularity(g, pop) + rng.uniform(0, 0.02))
    chosen = []
    overlap = a.max_overlap
    while len(chosen) < a.n:
        for g in pool:
            if g not in chosen and all(len(set(g) & set(c)) <= overlap for c in chosen):
                chosen.append(g)
            if len(chosen) == a.n:
                break
        overlap += 1  # relax only if the pool ran out
    if overlap - 1 > a.max_overlap:
        print(f"note: needed max overlap {overlap - 1} to fit {a.n} grids")

    last = draws[-1]
    print(f"Data: {len(draws)} draws, last #{last['draw']} {last['date']} -> {last['main']} + {last['bonus']}")
    print(f"Next draw: #{last['draw'] + 1}\n")
    print("Least popular numbers (others avoid):", sorted(pop, key=pop.get)[:12])
    print("Most popular numbers (others crowd):  ", sorted(pop, key=pop.get, reverse=True)[:12], "\n")
    for i, g in enumerate(chosen, 1):
        s = L.grid_popularity(g, pop)
        print(f"Grid {i}: {' '.join(f'{x:2d}' for x in g)}   popularity percentile {pct(s):4.1f}% "
              f"(lower = fewer people share your win)")
    used = sorted({x for g in chosen for x in g})
    print(f"\nDistinct numbers covered: {len(used)}/42")
    if a.save:
        import json
        from datetime import datetime
        from pathlib import Path
        out = Path(__file__).parent / "plays" / f"draw_{last['draw'] + 1}.json"
        out.parent.mkdir(exist_ok=True)
        if out.exists() and json.loads(out.read_text()).get("purchased"):
            raise SystemExit(f"{out.name} is already purchased - not overwriting it.")
        out.write_text(json.dumps({
            "draw": last["draw"] + 1,
            "created": datetime.now().isoformat(timespec="seconds"),
            "strategy": "anti_popular",
            "price_per_grid": 100000,
            "zeed": False,
            "purchased": False,
            "grids": [list(g) for g in chosen],
        }, indent=1))
        print(f"saved {len(chosen)} grids -> {out}")


if __name__ == "__main__":
    main()
