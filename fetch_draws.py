"""Fetch Lebanese Loto (6/42 + bonus) draw history from lldj.com public results endpoint.

Usage: python fetch_draws.py            # incremental update of data/draws.json
       python fetch_draws.py --full     # refetch everything
"""
import json
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

URL = "https://www.lldj.com/en/LatestResults/FetchLatestResults?draw={n}&section=loto"
OUT = Path(__file__).parent / "data" / "draws.json"

BALL_RE = re.compile(r'class="ball big\s*(extraball)?[^"]*">\s*(\d+)\s*</li>')
DATE_RE = re.compile(r"(\d{2})/(\d{2})/(\d{4})")


def _num(s):
    s = re.sub(r"[^\d]", "", s)
    return int(s) if s else 0


def fetch(n, retries=3):
    req = urllib.request.Request(
        URL.format(n=n), data=b"", method="POST",
        headers={"X-Requested-With": "XMLHttpRequest", "User-Agent": "Mozilla/5.0"},
    )
    for attempt in range(retries):
        try:
            html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
            break
        except Exception:
            if attempt == retries - 1:
                return None
            time.sleep(2 * (attempt + 1))
    balls = BALL_RE.findall(html)
    main = sorted(int(v) for extra, v in balls if not extra)
    bonus = [int(v) for extra, v in balls if extra]
    m = DATE_RE.search(html)
    if len(main) != 6 or not m:
        return None
    flat = re.sub(r"<[^>]+>", " ", html)
    flat = re.sub(r"\s+", " ", flat)
    tiers = {}
    for rank, label, total, winners, per in re.findall(
        r"\b([1-5]) (6 Good Numbers|5 Good Numbers \+ 1 Additional|5 Good Numbers|4 Good Numbers|3 Good Numbers) ([\d,]+) ([\d,]+) ([\d,]+)",
        flat,
    ):
        tiers[rank] = {"winners": _num(winners), "prize": _num(per), "total": _num(total)}
    return {
        "draw": n,
        "date": f"{m.group(3)}-{m.group(2)}-{m.group(1)}",
        "main": main,
        "bonus": bonus[0] if bonus else None,
        "tiers": tiers,
    }


def latest_draw_number():
    # walk forward from a known draw until the endpoint stops returning a valid draw
    n = 2469
    while fetch(n + 1):
        n += 1
    return n


def main():
    full = "--full" in sys.argv
    existing = {}
    if OUT.exists() and not full:
        existing = {d["draw"]: d for d in json.loads(OUT.read_text())}
    last = latest_draw_number()
    todo = [n for n in range(1, last + 1) if n not in existing]
    print(f"latest draw {last}; fetching {len(todo)} draws")
    done = 0
    with ThreadPoolExecutor(max_workers=4) as ex:
        for d in ex.map(fetch, todo):
            done += 1
            if d:
                existing[d["draw"]] = d
            if done % 200 == 0:
                print(f"  {done}/{len(todo)}")
    OUT.parent.mkdir(exist_ok=True)
    draws = [existing[k] for k in sorted(existing)]
    OUT.write_text(json.dumps(draws, separators=(",", ":")))
    missing = [n for n in range(1, last + 1) if n not in existing]
    print(f"saved {len(draws)} draws -> {OUT}; missing {len(missing)}: {missing[:20]}")


if __name__ == "__main__":
    main()
