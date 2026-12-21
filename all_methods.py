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

New set (added 2026-12-21, walk-forward tested in patterns.py):
  longrun        drawn most often over all 2,400+ draws (a ball-machine bias would show here)
  trend          rising: drawn more in the last 50 draws than the 300 before predict
  due_ratio      longest absence compared with the number's own average gap
  own_rhythm     each number's own history of gaps: most likely to end its gap now
  neighbors      next to the last draw's numbers (+-1)
  companions     drawn together with the last draw's numbers more than chance
  bonus_follow   came most often in the draw after the same bonus number as last time
  weekday        drawn most often on the same day (Monday or Thursday) as the next draw
  positional     most frequent number in each place (lowest .. highest) in the last 200 draws

Usage:
  python all_methods.py                     2 tickets per classic algorithm, print only
  python all_methods.py 2 --set new --save  2 per new algorithm -> plays/draw_<next>.json
  (--set classic | new | all)
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import date, datetime, timedelta
from itertools import combinations
from pathlib import Path

import numpy as np

import lotto_lib as L
import video_method as V
from spread import chance

ROOT = Path(__file__).parent
WINDOWS = (10, 50, 200, None)  # None = all draws


def next_draw_date(draws) -> date:
    d = date.fromisoformat(draws[-1]["date"]) + timedelta(days=1)
    while d.weekday() not in (0, 3):  # draws are on Monday and Thursday
        d += timedelta(days=1)
    return d


def week_half(day: date) -> int:
    """0 = a Monday draw (Sun-Tue, for the few moved draws), 1 = a Thursday draw (Wed-Sat)."""
    return 0 if day.weekday() in (6, 0, 1) else 1


class Data:
    """What the algorithms look at, computed once from the draw history.
    target: the date of the draw being predicted (default: the next Monday/Thursday)."""

    def __init__(self, draws, target: date | None = None):
        self.draws = draws
        self.target = target or next_draw_date(draws)
        self.cnt = {}
        for w in WINDOWS:
            c = Counter(x for d in (draws if w is None else draws[-w:]) for x in d["main"])
            self.cnt[w] = {x: c[x] for x in L.NUMS}
        last = {x: -1 for x in L.NUMS}
        for i, d in enumerate(draws):
            for x in d["main"]:
                last[x] = i
        self.gap = {x: len(draws) - last[x] for x in L.NUMS}  # 1 = drawn in the last draw
        self._combos = self._pop = self._pairs = None

    @property
    def pop(self):
        if self._pop is None:
            self._pop, _ = L.popularity_model(self.draws)
        return self._pop

    @property
    def pairs_all(self):
        """How often each pair (a < b) was drawn together, all draws."""
        if self._pairs is None:
            self._pairs = Counter(p for d in self.draws for p in combinations(sorted(d["main"]), 2))
        return self._pairs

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
    recent, alltime = Counter(p for d in D.draws[-window:] for p in combinations(sorted(d["main"]), 2)), D.pairs_all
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


# ---------------- new set (2026-12-21) ----------------
def longrun(D, n):
    return chunks(sorted(L.NUMS, key=lambda x: (-D.cnt[None][x], D.gap[x], x)), n)


def trend(D, n, recent=50, base=300):
    h = D.draws
    base = min(base, len(h) - recent)
    rc = Counter(x for d in h[-recent:] for x in d["main"])
    bc = Counter(x for d in h[-(recent + base):-recent] for x in d["main"])

    def z(x):  # how far above its own earlier rate the number ran lately
        p = (bc[x] + 1) / (base + 7)  # chance per draw before, pulled a little toward 1/7
        return (rc[x] - recent * p) / (recent * p * (1 - p)) ** 0.5

    return chunks(sorted(L.NUMS, key=lambda x: (-z(x), -rc[x], x)), n)


def due_ratio(D, n):
    N = len(D.draws)  # absence / own average gap; average gap = N / times drawn
    return chunks(sorted(L.NUMS, key=lambda x: (-D.gap[x] * D.cnt[None][x] / N, -D.gap[x], x)), n)


def own_rhythm(D, n):
    last, skips = {}, {x: [] for x in L.NUMS}
    for i, d in enumerate(D.draws):
        for x in d["main"]:
            if x in last:
                skips[x].append(i - last[x] - 1)  # draws missed between two appearances
            last[x] = i

    def hazard(x):  # of this number's past gaps that lasted this long, how many ended right here
        s = len(D.draws) - 1 - last.get(x, -1)
        ge = sum(v >= s for v in skips[x])
        eq = sum(v == s for v in skips[x])
        return (eq + 1) / (ge + 7)  # pulled toward 1/7 when there are few such gaps

    return chunks(sorted(L.NUMS, key=lambda x: (-hazard(x), -D.cnt[None][x], x)), n)


def neighbors(D, n):
    last = set(D.draws[-1]["main"])
    score = {x: (x - 1 in last) + (x + 1 in last) for x in L.NUMS}
    return chunks(sorted(L.NUMS, key=lambda x: (-score[x], -D.cnt[None][x], x)), n)


def companions(D, n):
    cnt, pc, last = D.cnt[None], D.pairs_all, D.draws[-1]["main"]

    def lift(y):  # mean over the last draw's numbers of: times together / (times x * times y)
        xs = [x for x in last if x != y]
        return sum(pc[(min(x, y), max(x, y))] / (cnt[x] * cnt[y]) for x in xs) / len(xs)

    return chunks(sorted(L.NUMS, key=lambda y: (-lift(y), -cnt[y], y)), n)


def bonus_follow(D, n):
    b = D.draws[-1]["bonus"]
    follow = Counter()
    for prev, nxt in zip(D.draws, D.draws[1:]):
        if prev["bonus"] == b:
            follow.update(nxt["main"])
    return chunks(sorted(L.NUMS, key=lambda x: (-follow[x], -D.cnt[None][x], x)), n)


def weekday(D, n, window=200):
    half = week_half(D.target)
    same = [d for d in D.draws if week_half(date.fromisoformat(d["date"])) == half][-window:]
    c = Counter(x for d in same for x in d["main"])
    return chunks(sorted(L.NUMS, key=lambda x: (-c[x], -D.cnt[None][x], x)), n)


def positional(D, n, window=200):
    h = [sorted(d["main"]) for d in D.draws[-window:]]
    pos = [Counter(g[i] for g in h) for i in range(6)]
    out, used = [], set()
    for _ in range(n):
        g = []
        for i in range(6):  # most frequent value for this place, above the previous one, room left
            cands = [v for v in range((g[-1] if g else 0) + 1, 43 - (5 - i)) if v not in used]
            if not cands:
                break
            g.append(min(cands, key=lambda v: (-pos[i][v], v)))
        if len(g) < 6:
            break
        out.append(g)
        used |= set(g)
    return out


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


CLASSIC = {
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
NEW = {
    "longrun": (longrun, "drawn most often over all draws (machine bias)"),
    "trend": (trend, "rising: more in the last 50 draws than the 300 before predict"),
    "due_ratio": (due_ratio, "longest absence vs the number's own average gap"),
    "own_rhythm": (own_rhythm, "its own gap history says this gap should end now"),
    "neighbors": (neighbors, "next to the last draw's numbers (+-1)"),
    "companions": (companions, "drawn with the last draw's numbers more than chance"),
    "bonus_follow": (bonus_follow, "came most after the same bonus as last draw"),
    "weekday": (weekday, "most drawn on the same weekday as the next draw"),
    "positional": (positional, "most frequent number in each place, last 200 draws"),
}
ALGOS = {**CLASSIC, **NEW}
SETS = {"classic": CLASSIC, "new": NEW, "all": ALGOS}
GRID_SCORING = {"anti_popular", "video_filters"}  # score all 5.2M grids: too slow to replay per draw


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("per_method", type=int, nargs="?", default=2)
    ap.add_argument("--set", choices=list(SETS), default="classic")
    ap.add_argument("--save", action="store_true")
    a = ap.parse_args()

    draws = L.load_draws()
    D = Data(draws)
    nxt = draws[-1]["draw"] + 1
    grids, labels = [], []
    print(f"Data: {len(draws)} draws, last #{draws[-1]['draw']} {draws[-1]['date']}: "
          f"{draws[-1]['main']} + {draws[-1]['bonus']}; next #{nxt} on {D.target:%A %d %b %Y}\n")
    for name, (algo, rule) in SETS[a.set].items():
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
            "strategy": f"all_methods:{a.set}", "per_method": a.per_method, "random": False,
            "price_per_grid": 100000, "zeed": False, "purchased": False,
            "methods": labels, "grids": grids}, indent=1))
        print(f"saved -> {out}")


if __name__ == "__main__":
    main()
