"""The "filter all combinations down, then pick unique grids" method from the wolfofbey video,
rebuilt on our own data, plus an honest walk-forward test of whether it helps.

Steps (same as the video):
  1. all 5,245,786 combinations of 6 from 1-42
  2. first pass      -> ~2M     parity, low/high, sum, decade concentration, consecutive runs
  3. more filters    -> ~290k   last digits, spread, lowest/highest number, primes, remainders,
                                3-in-a-row progressions, overlap with the last draw, history
  4. pick grids from the pool  (video: 5,000 at random; ours: least popular first)

Each filter keeps the values that covered most real draws (fitted on past draws only).

Usage:
  python video_method.py test                 walk-forward test on real draws (does it help?)
  python video_method.py pick 10              grids for the next draw from the filtered pool
  python video_method.py pick 10 --save       ... and save them to plays/draw_<next>.json
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import datetime
from itertools import combinations
from pathlib import Path

import numpy as np

import lotto_lib as L

ROOT = Path(__file__).parent
CACHE = ROOT / "data" / "all_combos.npy"
PRIMES = {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41}

# feature -> share of past draws whose values are kept (most common values first)
# (tuned so the pool sizes land near the video's: ~2M after the first pass, ~290k at the end)
STAGE1 = {"odd": 0.75, "low": 0.75, "sum": 0.60, "max_decade": 0.75, "consec": 0.75}
STAGE2 = {"last_digits": 0.75, "spread": 0.62, "lowest": 0.62, "highest": 0.62,
          "primes": 0.75, "mod3_max": 0.75, "ap3": 0.75, "overlap_last": 0.75}


def all_combos() -> np.ndarray:
    if CACHE.exists():
        return np.load(CACHE)
    flat = np.fromiter((x for c in combinations(range(1, 43), 6) for x in c),
                       dtype=np.int8, count=math.comb(42, 6) * 6)
    c = flat.reshape(-1, 6)
    np.save(CACHE, c)
    return c


def masks(c: np.ndarray) -> np.ndarray:
    return (np.left_shift(np.uint64(1), c.astype(np.uint64))).sum(axis=1, dtype=np.uint64)


def features(c: np.ndarray, prev: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """c: (n, 6) sorted grids. prev: (n, 6) the draw before each grid (for overlap)."""
    c = c.astype(np.int16)
    f = {
        "odd": (c % 2).sum(1),
        "low": (c <= 21).sum(1),
        "sum": c.sum(1),
        "consec": (np.diff(c, axis=1) == 1).sum(1),
        "spread": c[:, 5] - c[:, 0],
        "lowest": c[:, 0],
        "highest": c[:, 5],
        "primes": np.isin(c, list(PRIMES)).sum(1),
    }
    dec = np.minimum((c - 1) // 10, 3)  # 1-10, 11-20, 21-30, 31-42
    f["max_decade"] = np.stack([(dec == d).sum(1) for d in range(4)]).max(0)
    last = np.sort(c % 10, axis=1)
    f["last_digits"] = 1 + (np.diff(last, axis=1) != 0).sum(1)
    f["mod3_max"] = np.stack([((c % 3) == r).sum(1) for r in range(3)]).max(0)
    ap = np.zeros(len(c), dtype=np.int16)
    for i, j, k in combinations(range(6), 3):
        ap += (c[:, j] - c[:, i]) == (c[:, k] - c[:, j])
    f["ap3"] = ap
    if prev is not None:
        f["overlap_last"] = (c[:, :, None] == prev[:, None, :].astype(np.int16)).any(2).sum(1)
    return f


def fit_rules(train: list[dict], cover: dict[str, float]) -> dict[str, set]:
    """For each feature keep the most common values until `cover` of the past draws are covered."""
    c = np.array([sorted(d["main"]) for d in train[1:]])
    prev = np.array([sorted(d["main"]) for d in train[:-1]])
    f = features(c, prev)
    rules = {}
    for name, share in cover.items():
        vals, counts = np.unique(f[name], return_counts=True)
        order = np.argsort(-counts)
        kept, got = set(), 0
        for i in order:
            kept.add(int(vals[i]))
            got += counts[i]
            if got / counts.sum() >= share:
                break
        rules[name] = kept
    return rules


def passes(f: dict[str, np.ndarray], rules: dict[str, set]) -> np.ndarray:
    ok = np.ones(len(next(iter(f.values()))), dtype=bool)
    for name, kept in rules.items():
        if name in f:
            ok &= np.isin(f[name], list(kept))
    return ok


def history_ok(cmask: np.ndarray, past: list[dict]) -> np.ndarray:
    """Drop grids that already won or share 5 numbers with any past draw."""
    pm = masks(np.array([d["main"] for d in past]))
    five = set()
    for m in pm.tolist():
        b = m
        while b:
            low = b & -b
            five.add(m ^ low)
            b ^= low
    five = np.fromiter(five, dtype=np.uint64)
    ok = ~np.isin(cmask, pm)
    b = cmask.copy()
    for _ in range(6):
        low = b & (~b + np.uint64(1))
        ok &= ~np.isin(cmask ^ low, five)
        b ^= low
    return ok


def build_pool(draws: list[dict], c: np.ndarray, cmask: np.ndarray, verbose=True):
    r1, r2 = fit_rules(draws, STAGE1), fit_rules(draws, STAGE2)
    last = np.array(sorted(draws[-1]["main"]))
    f = features(c)
    f["overlap_last"] = np.isin(c, last).sum(1)
    s1 = passes(f, r1)
    s2 = s1 & passes(f, r2) & history_ok(cmask, draws)
    if verbose:
        print(f"All combinations : {len(c):>9,}")
        print(f"First pass       : {s1.sum():>9,}   ({100 * s1.mean():.1f}%)  {fmt_rules(r1)}")
        print(f"After all filters: {s2.sum():>9,}   ({100 * s2.mean():.2f}%)  {fmt_rules(r2)} + history")
    return s2, r1, r2


def fmt_rules(r):
    return ", ".join(f"{k} {sorted(v)}" if len(v) < 6 else f"{k} {min(v)}-{max(v)}" for k, v in r.items())


# ---------------------------------------------------------------- test
def cmd_test(a):
    """Rolling walk-forward: refit the filters on all draws BEFORE each block of a.step draws,
    then check that block. Exact numbers, no random simulation:
      * how often the real winning draw lands inside the pool, vs the pool's share of all combos
      * what a.tickets grids taken at random from the pool would have matched, on average
        (= match counts over the whole pool, scaled), vs a.tickets fully random grids."""
    draws = L.load_draws()
    c = all_combos()
    cmask = masks(c)
    f = features(c)
    n_all = len(c)
    in_pool, share, s1_in, s1_share = [], [], [], []
    hits = np.zeros(7)
    shown = []
    for b in range(a.start, len(draws), a.step):
        train, block = draws[:b], draws[b:b + a.step]
        r1, r2 = fit_rules(train, STAGE1), fit_rules(train, STAGE2)
        r2s = {k: v for k, v in r2.items() if k != "overlap_last"}
        ov = list(r2["overlap_last"])
        p1 = passes(f, r1)
        pool_c = c[p1 & passes(f, r2s) & history_ok(cmask, train)]
        tc = np.array([sorted(d["main"]) for d in block])
        tp = np.array([sorted(d["main"]) for d in draws[b - 1:b - 1 + len(block)]])
        tf = features(tc, tp)
        ok1 = passes(tf, r1)
        ok = ok1 & passes(tf, r2s) & history_ok(masks(tc), train) & np.isin(tf["overlap_last"], ov)
        for i, d in enumerate(block):
            pool = pool_c[np.isin(np.isin(pool_c, tp[i]).sum(1), ov)]
            share.append(len(pool) / n_all)
            in_pool.append(bool(ok[i]))
            s1_share.append(p1.mean())
            s1_in.append(bool(ok1[i]))
            hits += np.bincount(np.isin(pool, tc[i]).sum(1), minlength=7) * a.tickets / len(pool)
            if d["draw"] >= draws[-1]["draw"] - 9:
                shown.append((d["draw"], d["date"], d["main"], bool(ok[i]), len(pool)))
        print(f"  draws #{block[0]['draw']}-#{block[-1]['draw']}: {int(ok.sum())} of {len(block)} inside the pool",
              flush=True)

    n = len(in_pool)
    k, e = sum(in_pool), sum(share)
    sd = math.sqrt(sum(s * (1 - s) for s in share))
    print(f"\nWalk-forward over {n} draws (#{draws[a.start]['draw']}-#{draws[-1]['draw']}), "
          f"filters refitted every {a.step} draws on past draws only.\n")
    print("                    share of ALL combos kept   share of REAL draws kept   ratio")
    m1, r1_ = np.mean(s1_share), np.mean(s1_in)
    print(f"  first pass        {100 * m1:22.1f}%   {100 * r1_:22.1f}%   {r1_ / m1:5.2f}")
    print(f"  all filters       {100 * e / n:22.2f}%   {100 * k / n:22.2f}%   {k / e:5.2f}")
    print(f"\n  Winning draws inside the pool: {k} of {n}; pure chance predicts {e:.1f} +/- {sd:.1f} "
          f"(z = {(k - e) / sd:+.1f}).")
    print("  Ratio 1.00 / |z| < 2 = the filters throw away winning draws exactly as often as "
          "any other grid: no edge.\n")
    print(f"Video step 4 - {a.tickets:,} grids per draw from the pool, every one of the {n} draws "
          f"(cost {a.tickets * n * 100_000 / 1e9:,.0f} billion LBP):")
    print("  average number of grids matching    3          4        5       6")
    u = [a.tickets * n * L.p_match(m) for m in range(7)]
    print(f"  from the filtered pool          {hits[3]:9,.0f} {hits[4]:9,.0f} {hits[5]:8,.1f} {hits[6]:7,.2f}")
    print(f"  fully random grids              {u[3]:9,.0f} {u[4]:9,.0f} {u[5]:8,.1f} {u[6]:7,.2f}")
    print("\nLast 10 draws - was the winning grid inside the filtered pool?")
    for dn, date, main, inside, size in shown:
        print(f"  #{dn} {date} {' '.join(f'{x:2d}' for x in main)}  {'IN ' if inside else 'out'} "
              f"(pool {size:,}; 5,000 random picks from it hold it with chance "
              f"{100 * min(1, 5000 / size) if inside else 0:.2f}%)")


# ---------------------------------------------------------------- pick
def cmd_pick(a):
    import random
    draws = L.load_draws()
    c = all_combos()
    ok, _, _ = build_pool(draws, c, masks(c))
    pool = c[ok]
    pop, _ = L.popularity_model(draws)
    popv = np.array([0.0] + [pop[i] for i in range(1, 43)])
    score = popv[pool].sum(1)
    rng = random.Random(a.seed)
    order = np.argsort(score + np.array([rng.uniform(0, 0.02) for _ in range(len(pool))]))
    chosen, overlap = [], a.max_overlap
    top = pool[order[:max(5000, a.n * 600)]]
    while len(chosen) < a.n:
        for g in top:
            g = tuple(int(x) for x in g)
            if g not in chosen and all(len(set(g) & set(h)) <= overlap for h in chosen):
                chosen.append(g)
            if len(chosen) == a.n:
                break
        overlap += 1
    last = draws[-1]
    print(f"\nNext draw #{last['draw'] + 1} (last #{last['draw']} {last['date']}: {last['main']} + {last['bonus']})")
    for i, g in enumerate(chosen, 1):
        print(f"Grid {i:2d}: {' '.join(f'{x:2d}' for x in g)}")
    if a.save:
        out = ROOT / "plays" / f"draw_{last['draw'] + 1}.json"
        if out.exists() and json.loads(out.read_text()).get("purchased"):
            raise SystemExit(f"{out.name} is already purchased - not overwriting it.")
        out.write_text(json.dumps({
            "draw": last["draw"] + 1, "created": datetime.now().isoformat(timespec="seconds"),
            "strategy": "video_filters+anti_popular", "price_per_grid": 100000, "zeed": False,
            "purchased": False, "grids": [list(g) for g in chosen]}, indent=1))
        print(f"saved {len(chosen)} grids -> {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("test")
    t.add_argument("--start", type=int, default=500, help="first tested draw index")
    t.add_argument("--step", type=int, default=100, help="refit the filters every N draws")
    t.add_argument("--tickets", type=int, default=5000)
    p = sub.add_parser("pick")
    p.add_argument("n", type=int, nargs="?", default=4)
    p.add_argument("--max-overlap", type=int, default=1)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--save", action="store_true")
    a = ap.parse_args()
    {"test": cmd_test, "pick": cmd_pick}[a.cmd](a)


if __name__ == "__main__":
    main()
