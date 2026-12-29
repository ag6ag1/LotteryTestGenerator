"""8 tickets for the next draw from a consensus ranking, keeping the best possible chance of any prize.

Ranks all 42 numbers by the methods that did best in replay (weight = replay z) plus the prediction sites'
published picks. Tickets 1-7 take the numbers in rank order (all 42 once); ticket 8 takes the best number of tickets 1-6.

Usage: python consensus.py scores.json [--save]   (scores.json from site_methods.py)
"""
import json, sys
from datetime import datetime
from itertools import combinations
from pathlib import Path
import numpy as np
import lotto_lib as L

ROOT = Path(__file__).parent
SITES = {  # picks published for 31 Dec 2026, read 29 Dec 2026
    "yelleb": [[22, 4, 35, 16, 6, 19], [13, 7, 4, 19, 35, 23]],
    "lotteryfool": [[37, 5, 29, 4, 24, 34], [4, 22, 37, 7, 6, 28]],
    "lotteryguru_hot": [[30, 18, 5, 35, 17, 22, 33]],
}
D = L.load_draws()
Y = np.zeros((len(D), 42))
for i, d in enumerate(D):
    Y[i, np.array(d["main"]) - 1] = 1
S = json.loads(Path(sys.argv[1]).read_text())
R = {  # method: (weight, scores)
    "longrun": (2.1, Y.sum(0)),
    "trend": (1.6, Y[-50:].mean(0) - Y[-350:-50].mean(0)),
    "hot_200": (1.3, Y[-200:].sum(0)),
    "ewma_fast": (1.6, S["ewma_fast"]),
    "delta_gaps": (1.2, S["delta_gaps"]),
    "fluctuation_delta": (1.1, S["fluctuation_delta"]),
    "sites": (1.0, [sum(x in p for t in SITES.values() for p in t) for x in L.NUMS]),
}
z = sum(w * (np.array(s, float) - np.mean(s)) / np.std(s) for w, s in R.values()) / sum(w for w, _ in R.values())
rank = [int(x) + 1 for x in np.argsort(-z, kind="stable")]
T = [sorted(rank[i:i + 6]) for i in range(0, 42, 6)]
T.append(sorted(rank[i] for i in range(0, 36, 6)))
print("ranking, strongest first:", rank)
for i, g in enumerate(T, 1):
    print(i, g)
from spread import chance
from video_method import all_combos
c = all_combos()
assert len({x for g in T for x in g}) == 42 and max(len(set(a) & set(b)) for a, b in combinations(T, 2)) == 1
p = 100 * chance(T, c)
print(f"any prize {p:.2f}%  4+ {100 * chance(T, c, 4):.3f}%")
if "--save" in sys.argv:
    out = ROOT / "plays" / f"draw_{D[-1]['draw'] + 1}.json"
    if out.exists() and (lambda o: o.get("purchased") or o.get("buy_pressed"))(json.loads(out.read_text())):
        raise SystemExit(f"{out.name} is already purchased - not overwriting it.")
    out.write_text(json.dumps({"draw": D[-1]["draw"] + 1, "created": datetime.now().isoformat(timespec="seconds"),
        "strategy": f"consensus ranking of 6 methods + site picks, all 42 numbers (any prize {p:.2f}%)", "max_shared": 1,
        "price_per_grid": 100000, "zeed": False, "purchased": False, "grids": T}, indent=1))
    print("saved", out.name)
