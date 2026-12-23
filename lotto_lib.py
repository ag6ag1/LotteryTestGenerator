"""Core helpers for Lebanese Loto 6/42 analysis."""
import json
import math
import random
from collections import Counter
from itertools import combinations
from pathlib import Path

N, K = 42, 6
NUMS = list(range(1, N + 1))
DATA = Path(__file__).parent / "data" / "draws.json"
TOTAL_COMBOS = math.comb(N, K)


# What lldj actually pays: prizes above 400,000 LBP minus 20%, the 400,000 3-match prize in full.
# Seen in the online account's history: draw 2477's 4-match (2,263,224) was credited as 1,810,578,
# draw 2476's (2,511,229) as 2,008,983, while 3-match prizes came in at 400,000.
PRIZE_CUT, CUT_ABOVE = 0.20, 400_000


def paid(prize: float) -> float:
    return prize if prize <= CUT_ABOVE else prize * (1 - PRIZE_CUT)


def load_draws():
    return json.loads(DATA.read_text())


def p_match(k):
    """Hypergeometric probability that a 6-number grid matches exactly k drawn numbers."""
    return math.comb(K, k) * math.comb(N - K, K - k) / TOTAL_COMBOS


# ---------- structural features of a grid ----------
def features(grid):
    g = sorted(grid)
    consec = sum(1 for a, b in zip(g, g[1:]) if b == a + 1)
    return {
        "sum": sum(g),
        "odd": sum(x % 2 for x in g),
        "low": sum(x <= 21 for x in g),
        "consec_pairs": consec,
        "le31": sum(x <= 31 for x in g),  # "birthday" numbers
        "decades": len({(x - 1) // 10 for x in g}),
        "last_digits": len({x % 10 for x in g}),
    }


def balanced(grid, sum_lo=100, sum_hi=160):
    f = features(grid)
    return (sum_lo <= f["sum"] <= sum_hi and 2 <= f["odd"] <= 4 and 2 <= f["low"] <= 4
            and f["consec_pairs"] <= 1 and f["decades"] >= 3)


# ---------- popularity model (how many OTHER players pick each number) ----------
def popularity_model(draws, ridge=3.0, min_draw=1):
    """Estimate relative popularity of each number from prize-tier winner counts.

    Tier 4 (4 good numbers) winners ~ sales * f(popularity of the drawn numbers).
    Tier 4 pool total ~ fixed share of sales, so log(winners4 / total4) removes sales size.
    We regress it on 42 number indicators (+ era dummies keyed by the fixed tier-5 prize),
    using ridge regularisation. Positive coef = more people play that number.
    """
    import numpy as np

    rows, ys, eras = [], [], []
    for d in draws:
        if d["draw"] < min_draw:
            continue
        t4, t5 = d["tiers"].get("4"), d["tiers"].get("5")
        if not t4 or not t5 or t4["winners"] <= 0 or t4["total"] <= 0 or t5["winners"] <= 0:
            continue
        x = [0.0] * N
        for v in d["main"]:
            x[v - 1] = 1.0
        rows.append(x)
        # combine tier4 and tier5 signal: tier5 is the biggest count -> less noise
        ys.append(math.log(t5["winners"]) + math.log(t4["winners"]) - math.log(t4["total"]) * 2)
        eras.append(t5["prize"])
    era_vals = sorted(set(eras))
    E = np.array([[1.0 if e == v else 0.0 for v in era_vals] for e in eras])
    X = np.array(rows)
    y = np.array(ys)
    # demean y within era to remove era effects, then ridge on number indicators
    for j in range(E.shape[1]):
        m = E[:, j] == 1
        y[m] -= y[m].mean()
    Xc = X - X.mean(axis=0)
    beta = np.linalg.solve(Xc.T @ Xc + ridge * np.eye(N), Xc.T @ y)
    return {i + 1: float(beta[i]) for i in range(N)}, len(y)


def grid_popularity(grid, pop):
    return sum(pop[x] for x in grid)


# ---------- strategies: each takes history (list of draws, oldest first), rng, n_grids ----------
def _top(scores, k, rng, reverse=True):
    items = list(scores.items())
    rng.shuffle(items)  # random tie-breaks
    items.sort(key=lambda kv: kv[1], reverse=reverse)
    return [k_ for k_, _ in items[:k]]


def _grids_from_pool(pool, n_grids, rng):
    """Split a ranked pool into n grids of 6 (disjoint while pool lasts)."""
    grids = []
    pool = list(pool)
    for i in range(n_grids):
        chunk = pool[i * K:(i + 1) * K]
        if len(chunk) < K:
            extra = [x for x in NUMS if x not in chunk]
            chunk += rng.sample(extra, K - len(chunk))
        grids.append(sorted(chunk))
    return grids


def strat_random(hist, rng, n):
    return [sorted(rng.sample(NUMS, K)) for _ in range(n)]


def strat_random_disjoint(hist, rng, n):
    perm = rng.sample(NUMS, N)
    return [sorted(perm[i * K:(i + 1) * K]) for i in range(n)]


def make_hot(window):
    def s(hist, rng, n):
        c = Counter(x for d in hist[-window:] for x in d["main"])
        return _grids_from_pool(_top({x: c[x] for x in NUMS}, n * K, rng), n, rng)
    s.__name__ = f"hot_{window}"
    return s


def make_cold(window):
    def s(hist, rng, n):
        c = Counter(x for d in hist[-window:] for x in d["main"])
        return _grids_from_pool(_top({x: c[x] for x in NUMS}, n * K, rng, reverse=False), n, rng)
    s.__name__ = f"cold_{window}"
    return s


def strat_overdue(hist, rng, n):
    last = {x: -1 for x in NUMS}
    for i, d in enumerate(hist):
        for x in d["main"]:
            last[x] = i
    gap = {x: len(hist) - last[x] for x in NUMS}
    return _grids_from_pool(_top(gap, n * K, rng), n, rng)


def strat_hot_cold_mix(hist, rng, n):
    c = Counter(x for d in hist[-50:] for x in d["main"])
    ranked = _top({x: c[x] for x in NUMS}, N, rng)
    grids = []
    for i in range(n):
        hot = ranked[i * 3:(i + 1) * 3]
        cold = ranked[N - (i + 1) * 3:N - i * 3]
        grids.append(sorted(hot + cold))
    return grids


def strat_repeat_last(hist, rng, n):
    last = hist[-1]["main"]
    grids = []
    for _ in range(n):
        keep = rng.sample(last, 2)
        rest = rng.sample([x for x in NUMS if x not in keep], 4)
        grids.append(sorted(keep + rest))
    return grids


def strat_pairs(hist, rng, n, window=300):
    pc = Counter()
    for d in hist[-window:]:
        for a, b in combinations(d["main"], 2):
            pc[(a, b)] += 1
    grids, used = [], set()
    for _ in range(n):
        g = set()
        for (a, b), _c in pc.most_common():
            if a in used or b in used or a in g or b in g:
                continue
            g |= {a, b}
            if len(g) >= K:
                break
        while len(g) < K:
            g.add(rng.choice([x for x in NUMS if x not in g]))
        used |= g
        grids.append(sorted(g)[:K])
    return grids


def strat_markov(hist, rng, n, window=600):
    """Numbers that historically followed the last draw's numbers most often."""
    follow = Counter()
    h = hist[-window:]
    last = set(hist[-1]["main"])
    for prev, nxt in zip(h, h[1:]):
        if last & set(prev["main"]):
            w = len(last & set(prev["main"]))
            for x in nxt["main"]:
                follow[x] += w
    return _grids_from_pool(_top({x: follow[x] for x in NUMS}, n * K, rng), n, rng)


def strat_balanced_random(hist, rng, n):
    grids = []
    while len(grids) < n:
        g = sorted(rng.sample(NUMS, K))
        if balanced(g):
            grids.append(g)
    return grids


def make_anti_popular(pop):
    """Low-popularity numbers -> same hit chance, bigger share when you win (tiers 1-4)."""
    def s(hist, rng, n):
        best = []
        for _ in range(1500):
            g = sorted(rng.sample(NUMS, K))
            if balanced(g):
                best.append((grid_popularity(g, pop), g))
        best.sort()
        chosen, used = [], Counter()
        for _p, g in best:
            if all(used[x] == 0 for x in g) or len(chosen) * K >= 30:
                if sum(used[x] for x in g) <= 1:
                    chosen.append(g)
                    used.update(g)
            if len(chosen) == n:
                break
        while len(chosen) < n:
            chosen.append(best[len(chosen)][1])
        return chosen
    s.__name__ = "anti_popular_balanced"
    return s


def score(grid, draw):
    m = len(set(grid) & set(draw["main"]))
    bonus = draw["bonus"] in grid
    return m, bonus
