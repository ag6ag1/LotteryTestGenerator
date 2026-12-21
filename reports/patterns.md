# Pattern search and method replay

2476 draws, #1 (2002-09-12) to #2476 (2026-12-17).

## 1. Is the draw fair? (p < 0.05 = unusual; about 1 in 20 tests is unusual by luck)

Against 300 simulated fair histories:

| Test | Real | Fair (median) | p |
|---|---|---|---|
| number bias, all draws | 52.134 | 35.875 | 0.033 |
| number bias, last 500 draws | 33.492 | 34.948 | 0.588 |
| bias that lasts (1st vs 2nd half) | 0.248 | 0.010 | 0.063 |
| Monday vs Thursday numbers | 38.432 | 34.858 | 0.349 |
| repeats from the last draw | 1.022 | 0.997 | 0.246 |
| neighbours (+-1) of the last draw | 0.998 | 0.999 | 0.890 |
| last bonus in the next draw | 0.964 | 1.001 | 0.445 |
| pairs that stick together | 47.836 | 42.450 | 0.037 |
| back after a long absence (13+) | 0.991 | 1.003 | 0.571 |
| back after a short absence (0-2) | 1.020 | 1.000 | 0.053 |

Against the exact shape of all 5,245,786 combinations:

| Shape | chi2 | df | p |
|---|---|---|---|
| odd | 13.0 | 6 | 0.044 |
| low | 12.7 | 6 | 0.048 |
| sum | 126.6 | 126 | 0.468 |
| consec | 4.9 | 3 | 0.181 |
| max_decade | 8.4 | 3 | 0.039 |
| last_digits | 1.4 | 3 | 0.696 |
| spread | 16.7 | 29 | 0.967 |
| lowest | 19.1 | 24 | 0.749 |
| highest | 23.5 | 24 | 0.491 |
| primes | 4.3 | 5 | 0.513 |
| mod3_max | 7.7 | 3 | 0.054 |
| ap3 | 8.4 | 4 | 0.078 |

Unusual (p < 0.05): number bias, all draws, pairs that stick together, odd, low, max_decade out of 22 tests.

## 2. Replay: every method's 2 tickets on draws #501-#2476

Chance: 0.857 numbers caught per ticket, 2.91% of tickets with 3+. With 21 methods a real edge needs |z| > 3.04.

| Method | Caught per ticket | z | Tickets with 3+ | 1st half | 2nd half |
|---|---|---|---|---|---|
| longrun | 0.884 | +2.07 | 3.49% | 0.869 | 0.898 |
| trend | 0.877 | +1.52 | 2.78% | 0.867 | 0.886 |
| hot_200 | 0.874 | +1.34 | 3.19% | 0.855 | 0.894 |
| hot_cold_mix | 0.870 | +1.04 | 2.99% | 0.857 | 0.884 |
| weekday | 0.870 | +1.02 | 3.14% | 0.872 | 0.868 |
| bonus_follow | 0.870 | +0.98 | 2.91% | 0.863 | 0.877 |
| hot_10 | 0.869 | +0.96 | 3.26% | 0.856 | 0.883 |
| random (control) | 0.869 | +0.90 | 3.19% | 0.857 | 0.881 |
| hot_50 | 0.867 | +0.76 | 2.73% | 0.864 | 0.870 |
| markov_follow | 0.862 | +0.37 | 2.99% | 0.869 | 0.854 |
| repeaters | 0.861 | +0.31 | 3.11% | 0.868 | 0.854 |
| companions | 0.857 | -0.03 | 3.37% | 0.871 | 0.843 |
| pairs_300 | 0.856 | -0.07 | 2.96% | 0.859 | 0.853 |
| neighbors | 0.854 | -0.27 | 2.88% | 0.853 | 0.855 |
| own_rhythm | 0.852 | -0.36 | 2.99% | 0.852 | 0.853 |
| due_ratio | 0.852 | -0.40 | 2.66% | 0.862 | 0.842 |
| overdue | 0.848 | -0.72 | 2.51% | 0.857 | 0.839 |
| cold_200 | 0.847 | -0.82 | 2.76% | 0.838 | 0.856 |
| cold_10 | 0.845 | -0.96 | 2.63% | 0.866 | 0.824 |
| positional | 0.841 | -1.26 | 2.56% | 0.832 | 0.850 |
| cold_50 | 0.831 | -2.03 | 2.48% | 0.840 | 0.822 |

Methods beyond luck: none.

## 3. What one 100,000 LBP ticket is worth (average payback)

Prizes 2-5 pay back 26,169 LBP per ticket on average (last 50 draws, about 555,601 tickets sold per draw). The jackpot adds its size / 5,245,786, less sharing.

| Jackpot (LBP) | Value of a ticket | Average loss |
|---|---|---|
| 100 billion | 44,258 | 56% |
| 105 billion (tonight) | 45,162 | 55% |
| 250 billion | 71,390 | 29% |
| 500 billion | 116,610 | -17% |

Break-even jackpot: about 408 billion LBP. Jackpots won at the 400,000 3-match prize: 20, largest 252 billion, median 96 billion.

