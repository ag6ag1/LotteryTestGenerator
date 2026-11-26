# LotteryTestGenerator — Lebanese Loto 6/42

Tools to download the full LLDJ Loto history, test number-picking strategies honestly, and generate grids.

| File | What it does |
|---|---|
| `fetch_draws.py` | Downloads every draw (#1, 2002 → latest) incl. prize tiers & winner counts from lldj.com → `data/draws.json`. Run before each draw (incremental). |
| `lotto_lib.py` | Odds, grid features, popularity model, strategy implementations. |
| `analyze.py` | Ball-bias tests, popularity model, coverage maths, walk-forward backtest of 15 strategies → `reports/analysis.json`. |
| `generate.py` | Makes N grids for the next draw (default 4) using the anti-popular strategy. |
| `lbn_6_42_all.txt` | Complete corrected history (all 2,469 draws, newest first) in the same format as the original files. |
| `data/lldj_loto_history_chrome.json` | Same full history downloaded through Chrome on lldj.com (with prize tiers); verified identical to `data/draws.json`. |
| `check_plays.py` | After a draw: fetches results, scores every saved play in `plays/`, updates `plays/ledger.md` (cost, hits, winnings). |
| `plays/` | One JSON per draw with the grids played (`python generate.py 99 --max-overlap 2 --save`). |
| `previous/` | Original history files (658+7 entries; 24 had wrong dates/numbers/duplicates and 1,827 draws were missing — superseded by `lbn_6_42_all.txt`). |

## Findings (2,469 draws, 2002-09-12 → 2026-11-23)
- **Balls are fair.** Chi-square on number frequencies p = 0.11 (all), 0.70 (last 500). No number is "due" or "hot" in any exploitable way.
- **No predictive strategy beats random.** Hot/cold (10/50/200), overdue, hot+cold mix, repeat-last, pair frequency, Markov-follow, balanced filters: all within ±1.5 standard errors of the 0.857 matches/grid expected by chance.
- **What does work: playing unpopular numbers.** Popularity is estimated from winner counts (stable: split-half correlation 0.93). Out of sample (trained ≤ draw 2099, tested 2201–2469), when the drawn numbers were in the least-popular 20%, prizes per grid were **1.5× (4 good), 1.8× (5 good), 2.6× (5+bonus)** bigger than in the most-popular 20%. Least popular: 38 41 39 34 31 37 36 30 35 42. Most popular: 7 25 22 12 13 11 17 9 5 15 (birthdays / "lucky" numbers).
- **Spreading grids** (little overlap) raises P(at least one prize) for 4 grids from ~10.5% to ~11.6%.
- **Expected value is still negative:** ~66,000 LBP back per 100,000 LBP grid at current prize levels (before the popularity uplift). This is entertainment, not investment.

Odds per grid: 3 good 1 in 37 · any prize 1 in 34 · jackpot 1 in 5,245,786.
