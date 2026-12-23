"""Score saved plays (plays/draw_*.json) against official results and keep a ledger.

Usage: python check_plays.py            # fetches any new draws first, then scores
"""
import json
from pathlib import Path

import fetch_draws
import lotto_lib as L

ROOT = Path(__file__).parent
PLAYS = ROOT / "plays"
LEDGER = ROOT / "plays" / "ledger.md"

RANK = {6: "1", "5B": "2", 5: "3", 4: "4", 3: "5"}


def main():
    fetch_draws.main()
    draws = {d["draw"]: d for d in L.load_draws()}
    lines = ["| Draw | Date | Result | Grids | Bought | Cost | Hits (3/4/5/5+B/6) | Won (paid) | Net |",
             "|---|---|---|---|---|---|---|---|---|"]
    tot_cost = tot_won = 0
    for f in sorted(PLAYS.glob("draw_*.json")):
        p = json.loads(f.read_text())
        d = draws.get(p["draw"])
        cost = len(p["grids"]) * p["price_per_grid"] if p.get("purchased") else 0
        if not d:
            tot_cost += cost  # already spent, prize not known yet
            lines.append(f"| {p['draw']} | pending | – | {len(p['grids'])} | {'yes' if p.get('purchased') else 'no'} | {cost:,} | – | – | – |")
            continue
        hits = {3: 0, 4: 0, 5: 0, "5B": 0, 6: 0}
        gross = net = 0
        for g in p["grids"]:
            m, b = L.score(g, d)
            key = "5B" if (m == 5 and b) else m
            if key in hits:
                hits[key] += 1
                prize = d["tiers"].get(RANK[key], {}).get("prize", 0)
                gross += prize
                net += L.paid(prize)
        won = int(p.get("paid", round(net)))  # the amount credited, when copied from Account History
        p["result"] = {"main": d["main"], "bonus": d["bonus"], "hits": {str(k): v for k, v in hits.items()},
                       "won": won, "gross": gross}
        f.write_text(json.dumps(p, indent=1))
        if p.get("purchased"):
            tot_cost += cost
            tot_won += won
        res = " ".join(map(str, d["main"])) + f" +{d['bonus']}"
        h = "/".join(str(hits[k]) for k in (3, 4, 5, "5B", 6))
        lines.append(f"| {p['draw']} | {d['date']} | {res} | {len(p['grids'])} | {'yes' if p.get('purchased') else 'no (paper)'} "
                     f"| {cost:,} | {h} | {won:,} | {won - cost if p.get('purchased') else 0:+,} |")
        print(f"draw {p['draw']}: {len(p['grids'])} grids, hits 3/4/5/5+B/6 = {h}, won {won:,} LBP")
    lines.append(f"\n**Real money total:** spent {tot_cost:,} LBP, won {tot_won:,} LBP, net {tot_won - tot_cost:+,} LBP")
    lines.append(f"\nWon = what lldj pays: prizes above {L.CUT_ABOVE:,} LBP minus {L.PRIZE_CUT:.0%}, or the exact "
                 "amount credited when it was copied from Account History (\"paid\" in the play file).")
    LEDGER.write_text("# Plays ledger\n\n" + "\n".join(lines) + "\n", encoding="utf-8")
    print(f"ledger -> {LEDGER}")


if __name__ == "__main__":
    main()
