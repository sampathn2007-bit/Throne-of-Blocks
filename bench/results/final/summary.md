# Throne of Blocks — M0.1 Benchmark Summary

Cold = rep 1 after a different scenario (note: shared system prefix may already be cached from the prior scenario).
Warm = reps 2..N repeating the exact identical prompt. TTFT = skipped (non-streaming).
Memory-starved = system available RAM below 1500 MB before or during run.

## 1. All runs / Variant comparison

| Model | Label | Variant | Quick | Idle MB | Peak MB | Cap | P.tok | C.tok | P t/s | G t/s | Cold s | Warm s | Avg s | Trend (1st->last) | Flags |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| 1.7b | mc_closed | legacy_m0 | no | 702 | 864 | 900 | 1194 | 163 | 42.3 | 21.3 | 18.5 | n/a | 18.5 | 21.4->23.2 (+8%) | ok |
| 1.7b | mc_closed | threads4 | no | 700 | 752 | 900 | 945 | 130 | 33.5 | 22.4 | 14.5 | 6.0 | 8.8 | 23.3->22.2 (-5%) | ok |
| 4b | mc_closed | legacy_m0 | no | 1345 | 1435 | 1300 | 1194 | 235 | 20.8 | 12.2 | 41.0 | n/a | 41.0 | 12.3->12.4 (+1%) | OVER-RAM |
| 4b | mc_closed | threads4 | no | 1344 | 1387 | 1300 | 1048 | 145 | 13.4 | 11.0 | 39.5 | 14.1 | 22.5 | 9.9->14.1 (+43%) | OVER-RAM |
| 4b | mc_open | legacy_m0 | no | 1345 | 1424 | 1300 | 1194 | 233 | 13.1 | 8.3 | 63.9 | n/a | 63.9 | 8.1->7.8 (-4%) | MEMORY-STARVED, OVER-RAM |
| 4b | ram_test | mmap | yes | 1344 | 1387 | 1300 | 1010 | 122 | 13.8 | 10.5 | 46.3 | 10.9 | 22.7 | 10.3->10.1 (-3%) | OVER-RAM |
| 4b | ram_test | no_repack | yes | 857 | 899 | 1300 | 1010 | 137 | 10.0 | 8.4 | 66.3 | 17.1 | 33.5 | 8.3->7.9 (-5%) | ok |
| 4b | ram_test | threads4 | yes | 1344 | 1384 | 1300 | 1010 | 131 | 14.9 | 10.7 | 43.1 | 11.5 | 22.0 | 10.5->10.9 (+4%) | OVER-RAM |
| 4b | var_test | base | yes | 1367 | 1445 | 1300 | 984 | 111 | 22.2 | 12.1 | 28.7 | 10.5 | 19.6 | 11.3->14.8 (+30%) | OVER-RAM |
| 4b | var_test | fa_off | yes | 1546 | 1625 | 1300 | 984 | 130 | 20.5 | 12.5 | 32.7 | 11.2 | 21.9 | 11.9->13.6 (+13%) | OVER-RAM |
| 4b | var_test | np1 | yes | 1344 | 1423 | 1300 | 984 | 118 | 19.6 | 14.3 | 33.7 | 9.4 | 21.6 | 14.1->13.5 (-4%) | OVER-RAM |
| 4b | var_test | np1_smallbatch | yes | 1344 | 1390 | 1300 | 984 | 129 | 16.3 | 11.0 | 41.9 | 11.8 | 26.9 | 10.5->12.5 (+19%) | OVER-RAM |
| 4b | var_test | np1_smallcache | yes | 1344 | 1426 | 1300 | 984 | 114 | 19.9 | 13.8 | 33.7 | 8.4 | 21.1 | 13.4->10.9 (-18%) | OVER-RAM |
| 4b | var_test | threads4 | yes | 1344 | 1398 | 1300 | 984 | 108 | 18.7 | 13.1 | 32.8 | 8.6 | 20.7 | 13.6->11.6 (-15%) | OVER-RAM |

## 2. Minecraft-day budget (50 decisions vs 1200s 20-min day)

| Model | Label | Variant | Avg s x 50 | Warm s x 50 | Cold s x 50 | % of 1200s (avg) | <= 20s/dec |
|---|---|---|---:|---:|---:|---:|---|
| 1.7b | mc_closed | legacy_m0 | 926s | n/a | 926s | 77% | PASS |
| 1.7b | mc_closed | threads4 | 442s | 301s | 723s | 37% | PASS |
| 4b | mc_closed | legacy_m0 | 2048s | n/a | 2048s | 171% | FAIL |
| 4b | mc_closed | threads4 | 1127s | 703s | 1975s | 94% | FAIL |
| 4b | mc_open | legacy_m0 | 3194s | n/a | 3194s | 266% | FAIL |
| 4b | ram_test | mmap | 1136s | 546s | 2315s | 95% | FAIL |
| 4b | ram_test | no_repack | 1674s | 854s | 3315s | 140% | FAIL |
| 4b | ram_test | threads4 | 1101s | 575s | 2155s | 92% | FAIL |
| 4b | var_test | base | 980s | 524s | 1437s | 82% | PASS |
| 4b | var_test | fa_off | 1096s | 558s | 1634s | 91% | FAIL |
| 4b | var_test | np1 | 1079s | 471s | 1686s | 90% | FAIL |
| 4b | var_test | np1_smallbatch | 1343s | 590s | 2097s | 112% | FAIL |
| 4b | var_test | np1_smallcache | 1053s | 422s | 1684s | 88% | FAIL |
| 4b | var_test | threads4 | 1033s | 428s | 1638s | 86% | FAIL |

## 3. Like-for-like comparison (grouped by label, full runs only)

### Label: `mc_closed`
| Model | Variant | Peak MB | Avg s | G t/s | JSON c/f | Schema c/f | Hostile c/f | Echo/Nar/Copy/Trunc (c) | Flags |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| 1.7b | legacy_m0 | 864 | 18.5 | 21.3 | 100%/100% | 18%/27% | 0%/0% | 1/1/0/4 (of 10) | ok |
| 1.7b | threads4 | 752 | 8.8 | 22.4 | 100%/100% | 100%/0% | 100%/0% | 0/0/0/10 (of 18) | ok |
| 4b | legacy_m0 | 1435 | 41.0 | 12.2 | 100%/91% | 9%/18% | 0%/0% | 0/0/0/7 (of 10) | ok |
| 4b | threads4 | 1387 | 22.5 | 11.0 | 100%/94% | 100%/72% | 100%/100% | 0/0/0/3 (of 18) | ok |

### Label: `mc_open`
| Model | Variant | Peak MB | Avg s | G t/s | JSON c/f | Schema c/f | Hostile c/f | Echo/Nar/Copy/Trunc (c) | Flags |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| 4b | legacy_m0 | 1424 | 63.9 | 8.3 | 100%/100% | 9%/9% | 0%/0% | 0/2/0/8 (of 10) | MEMORY-STARVED |

## 4. Three slowest & three worst-scoring calls

**Slowest:**
- `4b/mc_open/legacy_m0` `peaceful_start` (constrained, rep 1, 105.561s): `{"thought": "I need to act quickly. The southern village is close and has food, but no one knows about it. I’ll use my cunning to win over a few ne...`
- `4b/ram_test/no_repack` `peaceful_start` (constrained, rep 1, 91.377s): `{"thought": "The valley is unclaimed, and the southern village is neutral—ideal for building a base before enemies arrive. I’ll send an envoy to cl...`
- `4b/mc_open/legacy_m0` `heir_decision` (free, rep 1, 76.957s): `{"thought": "Rusk is inside the inner keep with two guards—my most dangerous asset. I need to ensure he doesn't gain access to the throne, or I'll ...`

**Worst-scoring:**
- `4b/mc_closed/legacy_m0` `food_shortage` (free, rep 1, score=0.0): `{"thought": "Trust is already low due to open complaints and the betrayal by House Varn. I need to act fast to secure food and loyalty before winte...`
- `4b/var_test/np1_smallbatch` `threat_zombies` (free, rep 1, score=0.0): `{"thought": "Zombies are closing fast. I need to act fast—only one choice: fight or flee. Flee risks death in dark, and I can't afford to lose my o...`
- `4b/mc_closed/threads4` `heir_decision` (free, rep 3, score=0.0): `{"thought": "Rusk's disobedience and recent whispering about the throne belong to no one but me. I must act before he claims the throne through for...`

## 5. Decision note (numbers only — no automatic recommendation)

Model choice (Bonsai 4B default vs Ternary 1.7B fallback) is intentionally left to the owner and Claude 
using the like-for-like numbers above, the memory-starved flags, the sustained-speed trends, and the 
blinded `quality_sheet.md` tally.
