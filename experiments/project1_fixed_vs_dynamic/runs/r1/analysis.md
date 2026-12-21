# Fixed vs dynamic EQS weights — results

H repeated on identical initial conditions (24 pairs): mean |margin difference| 183.6, winner agreement 88%.

| Arm | Matches | Blue margin (mean ± sd) | W / L / D | Hold-score diff |
|---|---:|---:|---:|---:|
| dynamic | 144 | +146.2 ± 243.6 | 101 / 43 / 0 | +128.5 |
| manual | 144 | -292.7 ± 182.4 | 9 / 135 / 0 | -231.9 |
| mean | 144 | +80.2 ± 248.2 | 96 / 48 / 0 | +68.9 |

| Contrast | Estimate | 95% interval | Blocks used | Blocks excluded |
|---|---:|---:|---:|---:|
| D-M (primary) | +65.9 | [+19.5, +115.0] | 18 | 0 |
| D-H (secondary) | +438.9 | [+399.2, +481.2] | 18 | 0 |

Block means (the resampling unit):

- D-M (primary): B7(p2) -55.6, B8(p0) -110.8, B9(p1) +42.5, B10(p0) -99.1, B11(p2) +189.1, B12(p2) -10.0, B13(p0) -33.0, B14(p1) +69.0, B15(p0) +198.0, B16(p0) +48.8, B17(p2) +127.4, B18(p1) +27.2, B19(p2) +263.1, B20(p0) +104.1, B21(p1) +1.4, B22(p1) +273.2, B23(p2) +57.9, B24(p1) +93.4
- D-H (secondary): B7(p2) +450.9, B8(p0) +179.9, B9(p1) +425.0, B10(p0) +254.0, B11(p2) +605.8, B12(p2) +470.6, B13(p0) +286.6, B14(p1) +418.8, B15(p0) +437.0, B16(p0) +307.6, B17(p2) +415.0, B18(p1) +437.9, B19(p2) +729.4, B20(p0) +332.0, B21(p1) +538.9, B22(p1) +581.0, B23(p2) +451.0, B24(p1) +578.8
