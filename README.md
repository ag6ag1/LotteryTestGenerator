# LotteryTestGenerator — Lebanese Loto 6/42

Tools to download the full LLDJ Loto history, test number-picking strategies honestly, and generate grids.

| File | What it does |
|---|---|
| `fetch_draws.py` | Downloads every draw (#1, 2002 → latest) incl. prize tiers & winner counts from lldj.com → `data/draws.json`. Run before each draw (incremental). |
| `lotto_lib.py` | Odds, grid features, popularity model, strategy implementations. |
| `analyze.py` | Ball-bias tests, popularity model, coverage maths, walk-forward backtest of 15 strategies → `reports/analysis.json`. |
| `generate.py` | Makes N grids for the next draw (default 4) using the anti-popular strategy. |
| `all_methods.py` | N tickets per algorithm, no randomness (`--set classic` 13 algorithms, `--set new` 9 more, `--set all`), `--save` → `plays/`. `--max-shared K` makes one spread-out set: the methods take turns in replay order and no two tickets share more than K numbers (`auto` picks K; `--limit N` stops at N tickets). The Telegram `/prepare N` uses `--max-shared auto`. |
| `patterns.py` | Pattern search (22 fair-draw tests vs simulated histories and exact combination shapes), walk-forward replay of every algorithm, value of a ticket vs jackpot → `reports/patterns.md`. |
| `spread.py` | N grids spread over all 42 numbers (best chance that at least one grid gets 3+). |
| `site_methods.py`, `consensus.py` | Methods from prediction sites plus two small AI models, replayed on draws #501–#2479 (none beats chance: best z = +1.6), and 8 tickets from the consensus ranking of the best methods and the sites' picks. |
| `recheck.py` | Checks a saved play: chance of any prize, shared numbers, and how popular each ticket is with other players. |
| `video_method.py` | The "filter all combinations" method from the video, with a walk-forward test (no edge). |
| `bot/`, `autologin/` | Telegram bot (`/buy` → Confirm buys the saved grids) and the lldj sign-in / buy scripts it runs. |
| `lbn_6_42_all.txt` | Complete corrected history (all 2,469 draws, newest first) in the same format as the original files. |
| `data/lldj_loto_history_chrome.json` | Same full history downloaded through Chrome on lldj.com (with prize tiers); verified identical to `data/draws.json`. |
| `check_plays.py` | After a draw: fetches results, scores every saved play in `plays/`, updates `plays/ledger.md` (cost, hits, winnings). |
| `plays/` | One JSON per draw with the grids played (`python generate.py 99 --max-overlap 2 --save`). |
| `previous/` | Original history files (658+7 entries; 24 had wrong dates/numbers/duplicates and 1,827 draws were missing — superseded by `lbn_6_42_all.txt`). |

## Findings (2,477 draws, 2002-09-12 → 2026-12-21; details in `reports/patterns.md`)
- **A small long-run number bias, gone lately.** Against simulated fair histories, number frequencies over all draws are unusual (p = 0.03): 20, 14, 4, 12 came out most (≈ +2.4 standard deviations). The odd/even, low/high and pair tests lean the same way, so they are one effect, not several. Nothing is unusual in the last 500 draws (p = 0.59). (The older p = 0.11 under-counted, because it ignored that 6 balls are drawn without putting them back.)
- **No method beats chance in a replay.** 21 methods (13 classic, 9 new: long-run frequency, trend, gap ratio, own gap rhythm, neighbours, companions, bonus-follow, weekday, positional) each picked 2 tickets for every draw #501–#2477 from earlier draws only. Best: long-run frequency, 0.883 numbers per ticket vs 0.857 (z = +2.1). With 21 methods, a real edge would need z > 3.0. A random control scored z = +0.9.
- **Older summary:** hot/cold (10/50/200), overdue, hot+cold mix, repeat-last, pair frequency, Markov-follow, balanced filters were all within ±1.5 standard errors of chance in `analyze.py`.
- **What does work: playing unpopular numbers.** Popularity is estimated from winner counts (stable: split-half correlation 0.93). Out of sample (trained ≤ draw 2099, tested 2201–2469), when the drawn numbers were in the least-popular 20%, prizes per grid were **1.5× (4 good), 1.8× (5 good), 2.6× (5+bonus)** bigger than in the most-popular 20%. Least popular: 38 41 39 34 31 37 36 30 35 42. Most popular: 7 25 22 12 13 11 17 9 5 15 (birthdays / "lucky" numbers).
- **Spreading grids** (little overlap) raises P(at least one prize) without changing the average win. One ticket from each of the 22 methods: 41% when every method plays its own first ticket (some share 5 numbers), 53% when no two tickets share more than 1 number (`all_methods.py 1 --set all --max-shared 1`), against 48% for 22 random tickets. With 40 tickets: 79% against 69%.
- **Real money so far** (draws 2470–2479, 222 tickets): 8 three-number prizes (chance predicts 6.0) and 1 four-number prize (0.4): 5.01M LBP paid on 22.2M (5.46M before lldj's 20% cut), about what chance predicts (5.2M paid, without a jackpot).
- **What a ticket is worth depends on the jackpot, not the numbers.** lldj pays prizes above 400,000 LBP minus 20% (seen in the account history: Monday's 2,263,224 came in as 1,810,578); the 400,000 3-match prize is paid in full. After that cut, prizes 2–5 pay back about 23,500 LBP per 100,000 LBP ticket, and the jackpot adds about 0.8 LBP per 5.2 million LBP of jackpot. That makes a ticket worth ~39,500 LBP at a 111 billion jackpot and ~60,000 LBP at 250 billion. Break-even would need about 529 billion, and the largest jackpot won at today's prize levels was 252 billion. The worst time to play is right after a jackpot is won. This is entertainment, not investment.

Odds per grid: 3 good 1 in 37 · any prize 1 in 34 · jackpot 1 in 5,245,786.
