"""2 tickets (or N) from every real algorithm for the next draw. Nothing is random.

Each algorithm ranks the numbers (or whole grids) by its own rule. Ticket 1 is its best 6, ticket 2
its best 6 among the numbers ticket 1 didn't use, and so on. Ties are broken by fixed rules (the next
longer window, then the all-time count, then the lower number), so the same data always gives the
same tickets. random, random_disjoint and balanced_random are left out: they are random by design.

  hot_10 / hot_50 / hot_200     drawn most often in the last 10 / 50 / 200 draws
  cold_10 / cold_50 / cold_200  drawn least often in the last 10 / 50 / 200 draws
  overdue                       longest time since last drawn
  hot_cold_mix                  3 hottest + 3 coldest of the last 50 draws
  repeaters                     numbers of the last 2 draws that most often come back the next draw
  pairs_300                     the pairs drawn together most often in the last 300 draws
  markov_follow                 numbers that most often came right after draws like the last one
  anti_popular                  the least-played pattern-free grid (bigger share of a prize)
  video_filters                 in the video's filtered pool, the grid that looks most like a real draw

Usage:
  python all_methods.py            2 tickets per algorithm, print only
  python all_methods.py 3 --save   3 per algorithm -> plays/draw_<next>.json
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime
from itertools import combinations
from pathlib import Path

import numpy as np

import lotto_lib as L
import video_method as V
from spread import chance

ROOT = Path(__file__).parent
WINDOWS = (10, 50, 200, None)  # None = all draws


class Data:
    """What the algorithms look at, computed once from the draw history."""

    def __init__(self, draws):
        self.draws = draws
        self.cnt = {}
        for w in WINDOWS:
            c = Counter(x for d in (draws if w is None else draws[-w:]) for x in d["main"])
            self.cnt[w] = {x: c[x] for x in L.NUMS}
        last = {x: -1 for x in L.NUMS}
        for i, d in enumerate(draws):
            for x in d["main"]:
                last[x] = i
        self.gap = {x: len(draws) - last[x] for x in L.NUMS}  # 1 = drawn in the last draw
        self.pop, _ = L.popularity_model(draws)
        self._combos = None

    @property
    def combos(self):
        """All 5,245,786 grids and their bit masks (only for the grid-scoring algorithms)."""
        if self._combos is None:
            c = V.all_combos()
            self._combos = (c, V.masks(c))
        return self._combos


def chunks(order, n):
    return [sorted(order[i * 6:(i + 1) * 6]) for i in range(n) if len(order) >= (i + 1) * 6]


def rank_hot(D, w):
    chain = [v for v in WINDOWS if v is None or v >= w]
    return sorted(L.NUMS, key=lambda x: (*(-D.cnt[v][x] for v in chain), D.gap[x], x))


def rank_cold(D, w):
    chain = [v for v in WINDOWS if v is None or v >= w]
    return sorted(L.NUMS, key=lambda x: (*(D.cnt[v][x] for v in chain), -D.gap[x], x))


def hot(w):
    return lambda D, n: chunks(rank_hot(D, w), n)


def cold(w):
    return lambda D, n: chunks(rank_cold(D, w), n)


def overdue(D, n):
    return chunks(sorted(L.NUMS, key=lambda x: (-D.gap[x], -D.cnt[None][x], x)), n)


def hot_cold_mix(D, n):
    h, c = rank_hot(D, 50), rank_cold(D, 50)
    return [sorted(h[3 * i:3 * i + 3] + c[3 * i:3 * i + 3]) for i in range(min(n, 7))]


def repeaters(D, n):
    app, rep = Counter(), Counter()
    for prev, nxt in zip(D.draws, D.draws[1:]):
        for x in prev["main"]:
            app[x] += 1
            rep[x] += x in nxt["main"]
    rate = {x: rep[x] / app[x] for x in L.NUMS}
    order, seen = [], set()
    for group in [D.draws[-2:]] + [[d] for d in reversed(D.draws[:-2])]:  # last 2 draws first
        new = {x for d in group for x in d["main"]} - seen
        order += sorted(new, key=lambda x: (-rate[x], -D.cnt[None][x], x))
        seen |= new
        if len(seen) == 42:
            break
    return chunks(order, n)


def pairs(D, n, window=300):
    recent, alltime = Counter(), Counter()
    for i, d in enumerate(D.draws):
        for p in combinations(sorted(d["main"]), 2):
            alltime[p] += 1
            recent[p] += i >= len(D.draws) - window
    order = sorted(combinations(L.NUMS, 2), key=lambda p: (-recent[p], -alltime[p], p))
    out, used = [], set()
    for _ in range(n):
        g = []
        for a, b in order:
            if a not in used and b not in used and a not in g and b not in g:
                g += [a, b]
                if len(g) == 6:
                    break
        if len(g) < 6:
            break
        used |= set(g)
        out.append(sorted(g))
    return out


def markov(D, n, window=600):
    h, last = D.draws[-window:], set(D.draws[-1]["main"])
    follow = Counter()
    for prev, nxt in zip(h, h[1:]):
        w = len(last & set(prev["main"]))  # how much that draw looked like the last one
        for x in nxt["main"]:
            follow[x] += w
    return chunks(sorted(L.NUMS, key=lambda x: (-follow[x], -D.cnt[None][x], x)), n)


def best_disjoint(D, score, ok, n, lowest=False):
    """The best-scoring allowed grid, then the best one sharing no number with those before, ...
    (exact over all grids; an exact tie goes to the first grid in number order)."""
    c, cm = D.combos
    s = np.where(ok, -score if lowest else score, -np.inf)
    out, used = [], np.uint64(0)
    for _ in range(n):
        if used:
            s = np.where((cm & used) == 0, s, -np.inf)
        i = int(np.argmax(s))
        if not np.isfinite(s[i]):
            break
        out.append([int(x) for x in c[i]])
        used |= cm[i]
    return out


def pattern_free(c):
    """generate.pattern_free for all grids at once."""
    c = c.astype(np.int16)
    gaps = np.diff(c, axis=1)

    def distinct(a):
        return 1 + (np.diff(np.sort(a, axis=1), axis=1) != 0).sum(1)

    return (((gaps == 1).sum(1) <= 1) & (distinct((c - 1) // 10) >= 3)
            & (distinct(c % 10) >= 5) & (distinct(gaps) >= 3))


def anti_popular(D, n):
    c, _ = D.combos
    popv = np.array([0.0] + [D.pop[x] for x in L.NUMS])
    score = sum(popv[c[:, j]] for j in range(6))
    return best_disjoint(D, score, pattern_free(c), n, lowest=True)


def video_filters(D, n):
    c, cm = D.combos
    ok, _, _ = V.build_pool(D.draws, c, cm, verbose=False)
    past = np.array([sorted(d["main"]) for d in D.draws[1:]])
    prev = np.array([sorted(d["main"]) for d in D.draws[:-1]])
    fp, fc = V.features(past, prev), V.features(c)
    fc["overlap_last"] = np.isin(c, D.draws[-1]["main"]).sum(1)
    score = np.zeros(len(c))
    for name in [*V.STAGE1, *V.STAGE2]:  # log-share of real draws with the same value, per filter
        counts = np.bincount(fp[name], minlength=300).astype(float)
        if name == "sum":  # each exact sum is rare: smooth over +-5
            counts = np.convolve(counts, np.ones(11) / 11, mode="same")
        score += np.log(((counts + 0.5) / (counts + 0.5).sum())[fc[name]])
    return best_disjoint(D, score, ok, n)


ALGOS = {
    "hot_10": (hot(10), "drawn most often in the last 10 draws"),
    "hot_50": (hot(50), "drawn most often in the last 50 draws"),
    "hot_200": (hot(200), "drawn most often in the last 200 draws"),
    "cold_10": (cold(10), "drawn least often in the last 10 draws"),
    "cold_50": (cold(50), "drawn least often in the last 50 draws"),
    "cold_200": (cold(200), "drawn least often in the last 200 draws"),
    "overdue": (overdue, "longest time since last drawn"),
    "hot_cold_mix": (hot_cold_mix, "3 hottest + 3 coldest of the last 50 draws"),
    "repeaters": (repeaters, "numbers of the last 2 draws that most often come back next draw"),
    "pairs_300": (pairs, "pairs drawn together most often in the last 300 draws"),
    "markov_follow": (markov, "numbers that most often came right after draws like the last one"),
    "anti_popular": (anti_popular, "least-played pattern-free grid (bigger share if it wins)"),
    "video_filters": (video_filters, "video's filtered pool: the grid most like a real draw"),
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("per_method", type=int, nargs="?", default=2)
    ap.add_argument("--save", action="store_true")
    a = ap.parse_args()

    draws = L.load_draws()
    D = Data(draws)
    nxt = draws[-1]["draw"] + 1
    grids, labels = [], []
    print(f"Data: {len(draws)} draws, last #{draws[-1]['draw']} {draws[-1]['date']}: "
          f"{draws[-1]['main']} + {draws[-1]['bonus']}\n")
    for name, (algo, rule) in ALGOS.items():
        print(f"{name:14s} {rule}")
        got = 0
        for g in algo(D, a.per_method + 3):  # spares, in case a ticket repeats another algorithm's
            if got == a.per_method:
                break
            if g in grids:
                print(f"   (skipped {' '.join(map(str, g))}: same as {labels[grids.index(g)]})")
                continue
            grids.append(g)
            labels.append(name)
            got += 1
            print(f"   {len(grids):2d}. {' '.join(f'{x:2d}' for x in g)}")
        if got < a.per_method:
            print(f"   only {got} ticket(s) possible")

    c, _ = D.combos
    p3 = sum(L.p_match(k) for k in range(3, 7))
    print(f"\nDraw #{nxt}: {len(grids)} tickets = {len(grids) * 100_000:,} LBP (Zeed off), "
          f"{len({x for g in grids for x in g})}/42 numbers used")
    print(f"Chance at least one ticket gets 3+: {100 * chance(grids, c):.1f}% "
          f"({len(grids)} random tickets: {100 * (1 - (1 - p3) ** len(grids)):.1f}%)")

    if a.save:
        out = ROOT / "plays" / f"draw_{nxt}.json"
        if out.exists() and json.loads(out.read_text()).get("purchased"):
            raise SystemExit(f"{out.name} is already purchased - not overwriting it.")
        out.write_text(json.dumps({
            "draw": nxt, "created": datetime.now().isoformat(timespec="seconds"),
            "strategy": "all_methods", "per_method": a.per_method, "random": False,
            "price_per_grid": 100000, "zeed": False, "purchased": False,
            "methods": labels, "grids": grids}, indent=1))
        print(f"saved -> {out}")


if __name__ == "__main__":
    main()
