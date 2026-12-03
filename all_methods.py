"""One grid (or N) from EVERY method we have, for the next draw, saved as one play file.

Methods: the 15 backtest strategies in lotto_lib (random, hot/cold, overdue, pairs, markov,
balanced, anti-popular, ...) and the video's filtered-pool method (video_method.py). Each grid is labelled with its method, so after the
draw check_plays.py's result can be read per method.

Usage:
  python all_methods.py            1 grid per method, print only
  python all_methods.py 2 --save   2 grids per method -> plays/draw_<next>.json
"""
from __future__ import annotations

import argparse
import json
import random
from datetime import datetime
from pathlib import Path

import numpy as np

import lotto_lib as L
import video_method as V

ROOT = Path(__file__).parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("per_method", type=int, nargs="?", default=1)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--save", action="store_true")
    a = ap.parse_args()

    draws = L.load_draws()
    nxt = draws[-1]["draw"] + 1
    rng = random.Random(a.seed if a.seed is not None else nxt)
    pop, _ = L.popularity_model(draws)
    methods = {
        "random": L.strat_random, "random_disjoint": L.strat_random_disjoint,
        "hot_10": L.make_hot(10), "hot_50": L.make_hot(50), "hot_200": L.make_hot(200),
        "cold_10": L.make_cold(10), "cold_50": L.make_cold(50), "cold_200": L.make_cold(200),
        "overdue": L.strat_overdue, "hot_cold_mix": L.strat_hot_cold_mix,
        "repeat_last_2": L.strat_repeat_last, "pairs_300": L.strat_pairs,
        "markov_follow": L.strat_markov, "balanced_random": L.strat_balanced_random,
        "anti_popular": L.make_anti_popular(pop),
    }
    grids, labels = [], []

    def add(label, g):
        g = sorted(int(x) for x in g)
        if len(set(g)) == 6 and g not in grids:
            grids.append(g)
            labels.append(label)
            return True
        return False

    for name, fn in methods.items():
        got, tries = 0, 0
        while got < a.per_method and tries < 20:
            for g in fn(draws, rng, a.per_method - got):
                got += add(name, g)
            tries += 1

    # the video's method: random picks from the filtered pool (as in the video)
    c = V.all_combos()
    ok, _, _ = V.build_pool(draws, c, V.masks(c), verbose=False)
    pool = c[ok]
    nrng = np.random.default_rng(rng.randrange(2**32))
    got = 0
    while got < a.per_method:
        got += add("video_filters", pool[nrng.integers(len(pool))])

    print(f"Draw #{nxt}: {len(grids)} grids = {len(grids) * 100_000:,} LBP (Zeed off)\n")
    for i, (lab, g) in enumerate(zip(labels, grids), 1):
        print(f"{i:2d}. {' '.join(f'{x:2d}' for x in g)}   {lab}")

    if a.save:
        out = ROOT / "plays" / f"draw_{nxt}.json"
        if out.exists() and json.loads(out.read_text()).get("purchased"):
            raise SystemExit(f"{out.name} is already purchased - not overwriting it.")
        out.write_text(json.dumps({
            "draw": nxt, "created": datetime.now().isoformat(timespec="seconds"),
            "strategy": "all_methods", "price_per_grid": 100000, "zeed": False,
            "purchased": False, "methods": labels, "grids": grids}, indent=1))
        print(f"\nsaved -> {out}")


if __name__ == "__main__":
    main()
