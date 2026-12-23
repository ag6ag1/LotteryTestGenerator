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

One spread-out set (--max-shared K): the methods take turns in the order of the last replay
(reports/replay.json, written by patterns.py), and no two tickets of the set share more than K
numbers. Each method walks down its own ranking and skips only the numbers that would break the
rule, so its ticket keeps its top numbers wherever possible. The less tickets share, the fewer
win on the same draw and the more draws give at least one prize (the average win stays the same).
22 tickets, one per method, chance of at least one prize: 53% with K = 1, 47% with K = 2, 41% with
every method's plain first ticket, 48% for 22 random tickets. auto tries starting at K = 0..3,
loosens K only when no method has room left, and keeps the set with the best chance.

Usage:
  python all_methods.py                     2 tickets per classic algorithm, print only
  python all_methods.py 2 --set new --save  2 per new algorithm -> plays/draw_<next>.json
  python all_methods.py 1 --set all --max-shared 2 --save   one per method, spread out
  python all_methods.py 2 --set all --max-shared 2 --limit 4   the first 4 of that order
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
        self.cache = {}  # grid scores of the grid-scoring algorithms, computed once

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


class Ranked(list):
    """Tickets cut from one ranking of all 42 numbers; .order keeps that ranking, best first."""
    order: list = []


def chunks(order, n):
    out = Ranked(sorted(order[i * 6:(i + 1) * 6]) for i in range(n) if len(order) >= (i + 1) * 6)
    out.order = list(order)
    return out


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
    out = Ranked(sorted(h[3 * i:3 * i + 3] + c[3 * i:3 * i + 3]) for i in range(min(n, 7)))
    out.order = list(dict.fromkeys(x for hc in zip(h, c) for x in hc))  # hottest, coldest, 2nd hottest, ...
    return out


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
    out = Ranked(out)
    out.order = list(dict.fromkeys(x for p in order for x in p))  # numbers by their best pair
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
    out = Ranked(out)
    best = {v: max(p[v] for p in pos) for v in L.NUMS}  # how often it held its favourite place
    out.order = sorted(L.NUMS, key=lambda v: (-best[v], v))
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


def anti_popular(D, n, allowed=None):
    if "anti_popular" not in D.cache:
        c, _ = D.combos
        popv = np.array([0.0] + [D.pop[x] for x in L.NUMS])
        D.cache["anti_popular"] = (sum(popv[c[:, j]] for j in range(6)), pattern_free(c))
    score, ok = D.cache["anti_popular"]
    return best_disjoint(D, score, ok if allowed is None else ok & allowed, n, lowest=True)


def video_filters(D, n, allowed=None):
    if "video_filters" not in D.cache:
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
        D.cache["video_filters"] = (score, ok)
    score, ok = D.cache["video_filters"]
    return best_disjoint(D, score, ok if allowed is None else ok & allowed, n)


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


# ---------------- one set in which no two tickets share more than K numbers ----------------
def shares_ok(g, chosen, k):
    return all(len(set(g) & set(t)) <= k for t in chosen)


def fit_ranking(order, chosen, k, limit=50_000):
    """The best-ranked 6 numbers of `order` that share at most k numbers with every chosen ticket.
    Depth-first in rank order, so the ticket keeps the method's top numbers wherever it can."""
    sets = [set(t) for t in chosen]
    shared, pick, nodes = [0] * len(sets), [], 0

    def go(start):
        nonlocal nodes
        if len(pick) == 6:
            return True
        for i in range(start, len(order) - (5 - len(pick))):
            nodes += 1
            if nodes > limit:
                return False
            hit = [j for j, s in enumerate(sets) if order[i] in s]
            if any(shared[j] >= k for j in hit):
                continue
            for j in hit:
                shared[j] += 1
            pick.append(order[i])
            if go(i + 1):
                return True
            pick.pop()
            for j in hit:
                shared[j] -= 1
        return False

    return sorted(pick) if go(0) else None


def fit_mask(D, chosen, k):
    """Which of all 5.2M grids share at most k numbers with every chosen ticket."""
    _, cm = D.combos
    ok = np.ones(len(cm), bool)
    for t in chosen:
        ok &= np.bitwise_count(cm & np.uint64(sum(1 << x for x in t))) <= k
    return ok


def replay_order(names):
    """Methods in the order of the last replay (reports/replay.json from patterns.py, best first).
    The grid-scoring ones go last: they search all grids, so they can always fit the gaps."""
    f = ROOT / "reports" / "replay.json"
    z = json.loads(f.read_text())["z"] if f.exists() else {}
    ranked = sorted((m for m in names if m not in GRID_SCORING), key=lambda m: -z.get(m, -99.0))
    return ranked + [m for m in names if m in GRID_SCORING]


def fitted_ticket(D, name, chosen, k):
    """Method `name`'s best ticket sharing at most k numbers with every chosen one (None if none)."""
    algo = ALGOS[name][0]
    if name in GRID_SCORING:
        got = algo(D, 1, allowed=fit_mask(D, chosen, k))
        return (got[0], "its best grid that fits") if got else (None, None)
    tickets = algo(D, 7)
    if isinstance(tickets, Ranked):
        g = fit_ranking(tickets.order, chosen, k)
        return g, g and "its numbers ranked " + " ".join(
            str(tickets.order.index(x) + 1) for x in sorted(g, key=tickets.order.index))
    fits = [t for t in tickets if shares_ok(t, chosen, k)]  # no ranking to walk: its first ticket that fits
    return (fits[0], f"its ticket {tickets.index(fits[0]) + 1}") if fits else (None, None)


def spread_set(D, names, per_method, k, limit=None, relax=False):
    """Methods take turns, one ticket each per round, up to per_method each and `limit` in all,
    so that no two tickets of the whole set share more than k numbers. With relax, when no method
    can add a ticket any more, k goes up by one and the turns go on. Returns the tickets, their
    methods, which of the method's own picks each used, the methods left short, and the final k."""
    want = min(limit or 10 ** 6, per_method * len(names))
    grids, labels, notes, count = [], [], [], Counter()
    while len(grids) < want:
        added = False
        for name in names:
            if len(grids) >= want or count[name] >= per_method:
                continue
            g, note = fitted_ticket(D, name, grids, k)
            if g:
                grids.append(g)
                labels.append(name)
                notes.append(note)
                count[name] += 1
                added = True
        if not added:
            if not relax or k >= 5:
                break
            k += 1
    short = [m for m in names if count[m] < per_method] if len(grids) < want else []
    return grids, labels, notes, short, k


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("per_method", type=int, nargs="?", default=2)
    ap.add_argument("--set", choices=list(SETS), default="classic")
    ap.add_argument("--max-shared", default=None, metavar="K", choices=["auto", "0", "1", "2", "3", "4", "5"],
                    help="no two tickets of the set share more than K numbers; auto = try 0-3 and keep "
                         "the full set with the best chance of a prize")
    ap.add_argument("--limit", type=int, default=None, metavar="N", help="with --max-shared: stop at N tickets")
    ap.add_argument("--save", action="store_true")
    a = ap.parse_args()

    draws = L.load_draws()
    D = Data(draws)
    nxt = draws[-1]["draw"] + 1
    grids, labels = [], []
    print(f"Data: {len(draws)} draws, last #{draws[-1]['draw']} {draws[-1]['date']}: "
          f"{draws[-1]['main']} + {draws[-1]['bonus']}; next #{nxt} on {D.target:%A %d %b %Y}\n")
    c, _ = D.combos
    if a.max_shared is not None:
        names = replay_order(list(SETS[a.set]))
        want = min(a.limit or 10 ** 6, a.per_method * len(names))
        auto, best = a.max_shared == "auto", None
        for k in (range(4) if auto else [int(a.max_shared)]):  # auto: start at k, loosen only when stuck
            g, l, nt, short, k_end = spread_set(D, names, a.per_method, k, a.limit, relax=auto)
            p = chance(g, c) if g else 0.0
            if auto:
                print(f"   start at most {k} shared{f' (then {k_end} when out of room)' if k_end > k else ''}: "
                      f"{len(g)}/{want} tickets, chance of a prize {100 * p:.1f}%")
            if best is None or (len(g), p) > (len(best[2]), best[0]):
                best = (p, k_end, g, l, nt, short)
        _, a.max_shared, grids, labels, notes, short = best
        print(f"Methods take turns in replay order; no two tickets share more than {a.max_shared} numbers.")
        for i, (g, name, note) in enumerate(zip(grids, labels, notes), 1):
            print(f"   {i:2d}. {' '.join(f'{x:2d}' for x in g)}   {name:14s} {note}")
        if short:
            print(f"   no room left for more tickets from: {', '.join(short)}")
    for name, (algo, rule) in (SETS[a.set].items() if a.max_shared is None else ()):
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

    p3 = sum(L.p_match(k) for k in range(3, 7))
    most = max((len(set(g) & set(h)) for i, g in enumerate(grids) for h in grids[i + 1:]), default=0)
    print(f"\nDraw #{nxt}: {len(grids)} tickets = {len(grids) * 100_000:,} LBP (Zeed off), "
          f"{len({x for g in grids for x in g})}/42 numbers used, at most {most} shared by two tickets")
    print(f"Chance at least one ticket gets 3+: {100 * chance(grids, c):.1f}% "
          f"({len(grids)} random tickets: {100 * (1 - (1 - p3) ** len(grids)):.1f}%); "
          f"4+: {100 * chance(grids, c, 4):.2f}%; all 6: 1 in {round(L.TOTAL_COMBOS / len(grids)):,}")

    if a.save:
        out = ROOT / "plays" / f"draw_{nxt}.json"
        if out.exists() and json.loads(out.read_text()).get("purchased"):
            raise SystemExit(f"{out.name} is already purchased - not overwriting it.")
        out.write_text(json.dumps({
            "draw": nxt, "created": datetime.now().isoformat(timespec="seconds"),
            "strategy": f"all_methods:{a.set}", "per_method": a.per_method, "random": False,
            **({"max_shared": a.max_shared} if a.max_shared is not None else {}),
            "price_per_grid": 100000, "zeed": False, "purchased": False,
            "methods": labels, "grids": grids}, indent=1))
        print(f"saved -> {out}")


if __name__ == "__main__":
    main()
