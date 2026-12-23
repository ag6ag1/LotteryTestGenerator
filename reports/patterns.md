# Pattern search and method replay

2477 draws, #1 (2002-09-12) to #2477 (2026-12-21).

## 1. Is the draw fair? (p < 0.05 = unusual; about 1 in 20 tests is unusual by luck)

Against 300 simulated fair histories:

| Test | Real | Fair (median) | p |
|---|---|---|---|
| number bias, all draws | 51.809 | 36.230 | 0.027 |
| number bias, last 500 draws | 32.820 | 35.074 | 0.635 |
| bias that lasts (1st vs 2nd half) | 0.245 | 0.001 | 0.073 |
| Monday vs Thursday numbers | 38.455 | 34.951 | 0.369 |
| repeats from the last draw | 1.022 | 0.998 | 0.246 |
| neighbours (+-1) of the last draw | 0.998 | 1.000 | 0.877 |
| last bonus in the next draw | 0.964 | 1.001 | 0.412 |
| pairs that stick together | 47.772 | 42.680 | 0.037 |
| back after a long absence (13+) | 0.991 | 1.003 | 0.565 |
| back after a short absence (0-2) | 1.020 | 1.000 | 0.060 |

Against the exact shape of all 5,245,786 combinations:

| Shape | chi2 | df | p |
|---|---|---|---|
| odd | 12.6 | 6 | 0.049 |
| low | 12.9 | 6 | 0.045 |
| sum | 126.0 | 126 | 0.484 |
| consec | 4.8 | 3 | 0.184 |
| max_decade | 8.4 | 3 | 0.038 |
| last_digits | 1.4 | 3 | 0.704 |
| spread | 16.6 | 29 | 0.967 |
| lowest | 18.7 | 24 | 0.765 |
| highest | 23.3 | 24 | 0.501 |
| primes | 4.1 | 5 | 0.541 |
| mod3_max | 7.9 | 3 | 0.049 |
| ap3 | 8.4 | 4 | 0.078 |

Unusual (p < 0.05): number bias, all draws, pairs that stick together, odd, low, max_decade, mod3_max out of 22 tests.

## 2. Replay: every method's 2 tickets on draws #501-#2477

Chance: 0.857 numbers caught per ticket, 2.91% of tickets with 3+. With 21 methods a real edge needs |z| > 3.04.

| Method | Caught per ticket | z | Tickets with 3+ | 1st half | 2nd half |
|---|---|---|---|---|---|
| longrun | 0.883 | +2.06 | 3.49% | 0.869 | 0.898 |
| trend | 0.877 | +1.56 | 2.81% | 0.867 | 0.887 |
| hot_200 | 0.874 | +1.34 | 3.19% | 0.855 | 0.894 |
| hot_cold_mix | 0.871 | +1.05 | 2.98% | 0.857 | 0.884 |
| hot_10 | 0.870 | +1.01 | 3.29% | 0.856 | 0.884 |
| weekday | 0.870 | +1.01 | 3.14% | 0.872 | 0.868 |
| bonus_follow | 0.870 | +0.99 | 2.91% | 0.863 | 0.877 |
| random (control) | 0.869 | +0.91 | 3.19% | 0.857 | 0.881 |
| hot_50 | 0.867 | +0.79 | 2.73% | 0.864 | 0.871 |
| markov_follow | 0.862 | +0.37 | 2.98% | 0.869 | 0.854 |
| repeaters | 0.861 | +0.31 | 3.11% | 0.868 | 0.854 |
| companions | 0.857 | -0.02 | 3.36% | 0.871 | 0.843 |
| pairs_300 | 0.856 | -0.06 | 2.96% | 0.859 | 0.853 |
| neighbors | 0.854 | -0.26 | 2.88% | 0.853 | 0.855 |
| own_rhythm | 0.852 | -0.38 | 2.98% | 0.852 | 0.853 |
| due_ratio | 0.852 | -0.42 | 2.66% | 0.862 | 0.841 |
| overdue | 0.848 | -0.74 | 2.50% | 0.857 | 0.838 |
| cold_200 | 0.846 | -0.83 | 2.76% | 0.838 | 0.855 |
| cold_10 | 0.845 | -0.97 | 2.63% | 0.866 | 0.824 |
| positional | 0.841 | -1.23 | 2.55% | 0.832 | 0.851 |
| cold_50 | 0.831 | -2.02 | 2.48% | 0.840 | 0.823 |

Methods beyond luck: none.

## 3. What one 100,000 LBP ticket is worth (average payback)

Prizes 2-5 pay back 23,477 LBP per ticket on average (last 50 draws, about 562,251 tickets sold per draw). The jackpot adds its size / 5,245,786, less sharing. All counted as paid: prizes above 400,000 LBP minus 20% (seen in the account history), the 400,000 3-match prize in full.

| Jackpot (LBP) | Value of a ticket | Average loss |
|---|---|---|
| 100 billion | 37,939 | 62% |
| 111 billion (next draw) | 39,529 | 60% |
| 250 billion | 59,631 | 40% |
| 500 billion | 95,785 | 4% |

Break-even jackpot: about 529 billion LBP. Jackpots won at the 400,000 3-match prize: 20, largest 252 billion, median 96 billion.

