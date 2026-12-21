# Dynamic weights vs the best fixed candidate (r2) — results

Dev stage (selection only, not a result). Rule: highest mean Blue score margin over the candidate's 48 dev matches; all 240 dev matches must be valid; ties go to the larger t.

| Candidate | t (weight on M) | Matches | Blue margin (mean ± sd) | W / L / D |
|---|---:|---:|---:|---:|
| f000 | 0.00 | 48 | -303.6 ± 163.4 | 3 / 45 / 0 |
| f025 | 0.25 | 48 | -278.0 ± 174.1 | 3 / 45 / 0 |
| f050 | 0.50 | 48 | -170.1 ± 219.9 | 8 / 40 / 0 |
| f075 | 0.75 | 48 | -53.5 ± 275.3 | 20 / 28 / 0 |
| **f100** (selected) | 1.00 | 48 | +136.8 ± 234.9 | 35 / 13 / 0 |

Test stage.

| Arm | Matches | Blue margin (mean ± sd) | W / L / D | Hold-score diff |
|---|---:|---:|---:|---:|
| dynamic | 144 | +110.1 ± 230.2 | 98 / 46 / 0 | +97.1 |
| tuned | 144 | +86.9 ± 244.9 | 90 / 54 / 0 | +75.8 |

| Contrast | Estimate | 95% interval | Blocks used | Blocks excluded |
|---|---:|---:|---:|---:|
| D-tuned (primary) | +23.3 | [-11.3, +55.7] | 18 | 0 |

Block means (the resampling unit): B7(p0) +95.2, B8(p1) -100.4, B9(p2) +113.8, B10(p0) +69.5, B11(p1) -179.8, B12(p2) -52.8, B13(p0) +24.9, B14(p1) +6.4, B15(p2) -72.8, B16(p0) -10.2, B17(p1) +35.4, B18(p2) +148.1, B19(p0) +99.6, B20(p1) +33.2, B21(p2) +98.6, B22(p0) +72.9, B23(p1) +38.6, B24(p2) -1.6
