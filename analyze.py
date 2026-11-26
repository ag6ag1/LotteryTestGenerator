"""Statistical tests + walk-forward backtest of number-selection strategies.

Writes reports/analysis.json and prints a summary.
"""
import json
import math
import random
import statistics
from collections import Counter
from pathlib import Path

import lotto_lib as L

GRIDS = 4          # grids per draw (user budget: 4 x 100,000 LBP)
START = 300        # first draw index used for testing (needs history before it)
SEEDS = 5          # repeat randomised strategies to reduce noise

OUT = Path(__file__).parent / "reports"


def chi_square_uniform(draws):
    c = Counter(x for d in draws for x in d["main"])
    exp = len(draws) * L.K / L.N
    chi = sum((c[x] - exp) ** 2 / exp for x in L.NUMS)
    # df = 41 ; normal approx of chi-square p-value (Wilson-Hilferty)
    df = L.N - 1
    z = ((chi / df) ** (1 / 3) - (1 - 2 / (9 * df))) / math.sqrt(2 / (9 * df))
    p = 0.5 * math.erfc(z / math.sqrt(2))
    return chi, p, c, exp


def serial_test(draws):
    """Does a number drawn last time appear again more than chance (6*6/42 = 0.857)?"""
    rep = [len(set(a["main"]) & set(b["main"])) for a, b in zip(draws, draws[1:])]
    return statistics.mean(rep), 36 / 42


def backtest(draws, strategies):
    exp = {k: L.p_match(k) for k in range(7)}
    results = {}
    for name, fn in strategies.items():
        seeds = SEEDS if name not in ("pairs_300",) else 1
        hits = Counter()
        tot_match = 0
        n_grids = 0
        halves = [[0, 0], [0, 0]]  # [matches, grids] for first / second half (OOS check)
        mid = (START + len(draws)) // 2
        for seed in range(seeds):
            rng = random.Random(seed * 7919 + 17)
            for t in range(START, len(draws)):
                grids = fn(draws[:t], rng, GRIDS)
                for g in grids:
                    m, b = L.score(g, draws[t])
                    hits[(m, b and m == 5)] += 1
                    tot_match += m
                    n_grids += 1
                    h = halves[0 if t < mid else 1]
                    h[0] += m
                    h[1] += 1
        mean = tot_match / n_grids
        sd = math.sqrt(36 / 42 * (1 - 6 / 42) * (42 - 6) / (42 - 1))  # hypergeometric sd
        z = (mean - 36 / 42) / (sd / math.sqrt(n_grids / seeds))  # seeds are not independent samples
        ge3 = sum(v for (m, _), v in hits.items() if m >= 3) / n_grids
        results[name] = {
            "grids": n_grids,
            "mean_matches": mean,
            "expected": 36 / 42,
            "z": z,
            "rate_3plus": ge3,
            "expected_3plus": sum(exp[k] for k in (3, 4, 5, 6)),
            "hits": {f"{m}{'+B' if b else ''}": v for (m, b), v in sorted(hits.items())},
            "first_half_mean": halves[0][0] / halves[0][1],
            "second_half_mean": halves[1][0] / halves[1][1],
        }
        print(f"{name:24s} mean={mean:.4f} (exp .8571) z={z:+.2f}  3+={ge3*100:.2f}% "
              f"(exp {results[name]['expected_3plus']*100:.2f}%)  H1={halves[0][0]/halves[0][1]:.4f} H2={halves[1][0]/halves[1][1]:.4f}")
    return results


def coverage_prob(n_grids=4, trials=200000, disjoint=True, seed=1):
    """P(at least one grid with 3+ matches) for disjoint vs independent random grids."""
    rng = random.Random(seed)
    win = 0
    for _ in range(trials):
        draw = set(rng.sample(L.NUMS, 6))
        if disjoint:
            perm = rng.sample(L.NUMS, 42)
            grids = [perm[i * 6:(i + 1) * 6] for i in range(n_grids)]
        else:
            grids = [rng.sample(L.NUMS, 6) for _ in range(n_grids)]
        if any(len(draw & set(g)) >= 3 for g in grids):
            win += 1
    return win / trials


def main():
    draws = L.load_draws()
    OUT.mkdir(exist_ok=True)
    report = {"n_draws": len(draws), "first": draws[0]["date"], "last": draws[-1]["date"]}

    print("== Ball bias tests ==")
    for label, sub in (("all", draws), ("last 500", draws[-500:]), ("last 200", draws[-200:])):
        chi, p, c, exp = chi_square_uniform(sub)
        print(f"{label:9s}: chi2={chi:.1f} df=41 p={p:.3f}  most={c.most_common(3)} least={c.most_common()[-3:]}")
        report[f"chi2_{label}"] = {"chi2": chi, "p": p, "freq": dict(c), "expected": exp}
    rep, exp_rep = serial_test(draws)
    print(f"repeat-from-last-draw mean overlap {rep:.4f} vs chance {exp_rep:.4f}")
    report["serial"] = {"observed": rep, "expected": exp_rep}

    feats = [L.features(d["main"]) for d in draws]
    report["structure"] = {
        k: {"mean": statistics.mean(f[k] for f in feats), "p10": sorted(f[k] for f in feats)[len(feats) // 10],
            "p90": sorted(f[k] for f in feats)[9 * len(feats) // 10]}
        for k in feats[0]
    }
    report["balanced_share_of_draws"] = sum(L.balanced(d["main"]) for d in draws) / len(draws)
    print(f"share of real draws passing 'balanced' filter: {report['balanced_share_of_draws']:.3f}")

    print("\n== Popularity model (from winner counts) ==")
    pop, n_used = L.popularity_model(draws)
    ranked = sorted(pop, key=pop.get)
    print(f"fit on {n_used} draws; least popular: {ranked[:10]}; most popular: {ranked[-10:][::-1]}")
    # split-half stability: does popularity estimated on early draws agree with late draws?
    half = len(draws) // 2
    p1, _ = L.popularity_model(draws[:half])
    p2, _ = L.popularity_model(draws[half:])
    import numpy as np
    stab = float(np.corrcoef([p1[x] for x in L.NUMS], [p2[x] for x in L.NUMS])[0, 1])
    le31 = statistics.mean(pop[x] for x in range(1, 32)) - statistics.mean(pop[x] for x in range(32, 43))
    print(f"split-half correlation of popularity estimates: {stab:.2f}; birthday(1-31) minus 32-42 effect: {le31:+.3f}")
    report["popularity"] = {"coef": pop, "n": n_used, "split_half_corr": stab, "birthday_effect": le31}

    print("\n== Coverage: P(at least one 3+ prize) with 4 grids ==")
    pd, pi = coverage_prob(disjoint=True), coverage_prob(disjoint=False)
    print(f"disjoint grids {pd*100:.2f}%   independent random grids {pi*100:.2f}%")
    report["coverage"] = {"disjoint": pd, "independent": pi}

    print(f"\n== Walk-forward backtest ({GRIDS} grids/draw, draws {START}..{len(draws)-1}) ==")
    strategies = {
        "random": L.strat_random,
        "random_disjoint": L.strat_random_disjoint,
        "hot_10": L.make_hot(10), "hot_50": L.make_hot(50), "hot_200": L.make_hot(200),
        "cold_10": L.make_cold(10), "cold_50": L.make_cold(50), "cold_200": L.make_cold(200),
        "overdue": L.strat_overdue,
        "hot_cold_mix": L.strat_hot_cold_mix,
        "repeat_last_2": L.strat_repeat_last,
        "pairs_300": L.strat_pairs,
        "markov_follow": L.strat_markov,
        "balanced_random": L.strat_balanced_random,
        "anti_popular": L.make_anti_popular(pop),
    }
    report["backtest"] = backtest(draws, strategies)
    (OUT / "analysis.json").write_text(json.dumps(report, indent=1))
    print(f"\nsaved {OUT / 'analysis.json'}")


if __name__ == "__main__":
    main()
