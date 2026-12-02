# DE-017 — Road Length Statistics and UNEP Debris Boundary Sensitivity

- Branch: `task/DE-017-road-length-debris-sensitivity`
- Date: 2026-12-02
- Status: Implementation and validation complete. Pull request review pending.
- Pull request: [DE-017 — Road Length Statistics and UNEP Debris Boundary Sensitivity (#13)](https://github.com/sedra-fares/RubbleLoop/pull/13)

Verified the [DE-015 merge](https://github.com/sedra-fares/RubbleLoop/pull/12) and branched from updated `main` at `eaf6b81`. DE-016 comprehensive building classification remains [deferred](DE-014-residential-areas.md#follow-up-decision) because of insufficient building-type information. This task reads existing data for diagnostics.

## UNOSAT road length

Reprojected raw and processed road geometries to EPSG:32636 and calculated planar XY lengths from geometry. Original length attributes and Z coordinates were not used. Grouped by original `Classification3` including NULL. Counts and class lengths reconcile with the overall totals. The percentage of all length uses each table's total. The classified percentage uses only the lengths with a non-null classification.

Summed feature lengths may include overlapping road representations, so they do not establish unique network length. Damage classifications cannot establish road passability.

### Processed Gaza roads

Classified-length denominator: **3,575.077192 km**.

| Class | Features | Length (m) | Length (km) | % of all length | % of classified length |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 · Destroyed | 20,000 | 1,510,645.673 | 1,510.645673 | 33.617% | 42.255% |
| 2 · Severely affected | 6,847 | 484,334.361 | 484.334361 | 10.778% | 13.548% |
| 3 · Moderately affected | 20,945 | 1,484,078.353 | 1,484.078353 | 33.026% | 41.512% |
| 4 · Obstacles | 26 | 2,756.004 | 2.756004 | 0.061% | 0.077% |
| 5 · No visible damage | 1,316 | 93,262.801 | 93.262801 | 2.075% | 2.609% |
| Unknown (NULL) | 13,337 | 918,576.874 | 918.576874 | 20.442% | — |
| **Total** | **62,471** | **4,493,654.066** | **4,493.654066** | **100%** | — |

### Raw UNOSAT roads

Classified-length denominator: **3,575.085646 km**.

| Class | Features | Length (m) | Length (km) | % of all length | % of classified length |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 · Destroyed | 20,000 | 1,510,653.126 | 1,510.653126 | 33.611% | 42.255% |
| 2 · Severely affected | 6,847 | 484,334.361 | 484.334361 | 10.776% | 13.547% |
| 3 · Moderately affected | 20,945 | 1,484,079.353 | 1,484.079353 | 33.019% | 41.512% |
| 4 · Obstacles | 26 | 2,756.004 | 2.756004 | 0.061% | 0.077% |
| 5 · No visible damage | 1,316 | 93,262.801 | 93.262801 | 2.075% | 2.609% |
| Unknown (NULL) | 13,342 | 919,497.329 | 919.497329 | 20.458% | — |
| **Total** | **62,476** | **4,494,582.975** | **4,494.582975** | **100%** | — |

### Boundary comparison by OBJECTID

All retained classifications match raw, including NULLs. Five raw records entirely outside Gaza were excluded (707.750 m, all NULL). Five retained records crossed the boundary and were shortened (221.159 m). No retained records lengthened beyond 0.000001 m. The net removed length is **928.909 m**, or **0.928909 km**.

| OBJECTID | Outcome | Class | Raw length (m) | Saved length (m) | Removed (m) |
| ---: | --- | --- | ---: | ---: | ---: |
| 13227 | Excluded | NULL | 26.720 | 0.000 | 26.720 |
| 13640 | Excluded | NULL | 170.171 | 0.000 | 170.171 |
| 13641 | Excluded | NULL | 170.176 | 0.000 | 170.176 |
| 13642 | Excluded | NULL | 170.270 | 0.000 | 170.270 |
| 13643 | Excluded | NULL | 170.413 | 0.000 | 170.413 |
| 13228 | Shortened | NULL | 170.393 | 146.414 | 23.979 |
| 13639 | Shortened | NULL | 170.151 | 85.760 | 84.391 |
| 13644 | Shortened | NULL | 170.411 | 66.077 | 104.335 |
| 24112 | Shortened | 3 | 33.224 | 32.224 | 1.000 |
| 42766 | Shortened | 1 | 12.168 | 4.714 | 7.454 |

## UNEP boundary sensitivity

Used original unclipped hexagons and the Gaza boundary in EPSG:32636. A retains the original estimate for each positive-area intersection. B retains the original estimate if the **original** centroid is covered by the boundary, including its edge. C weights a known original estimate by intersection area divided by **original** hexagon area. Boundary touches with zero area do not qualify for A or C.

Partial intersections have a positive fraction smaller than 1 apart from a dimensionless `1e-9` roundoff allowance. Raw fractions ranged from 0.0000912171 to 1.0, with none outside the allowed interval. Reproduced the historical 520 crossing cells: 122 known and 398 missing estimates, with an original known sum of 416,984.45 t. There were no recorded zero estimates. The 3.501648 km² without source-cell coverage is a distinct gap.

| Method | Included | Known | Unknown | Known total (t) | Change from A (t) | Absolute difference (t) | Change from A (%) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A · Full on intersection | 6,939 | 5,542 | 1,397 | 54,720,544.34 | 0.00 | 0.00 | 0.00000% |
| B · Full if centroid covered | 6,666 | 5,504 | 1,162 | 54,664,573.72 | -55,970.62 | 55,970.62 | -0.10228% |
| C · Proportional area | 6,939 | 5,542 | 1,397 | 54,633,861.00 | -86,683.34 | 86,683.34 | -0.15841% |

| Crossing cells only | Included | Known | Unknown | Known contribution (t) |
| --- | ---: | ---: | ---: | ---: |
| A | 520 | 122 | 398 | 416,984.45 |
| B | 247 | 84 | 163 | 361,013.82 |
| C | 520 | 122 | 398 | 330,301.11 |

Proportional weighting assumes a uniform distribution within each hexagon. Debris can be concentrated within a small part of a cell, so this assumption provides no guarantee of greater accuracy. Methods B and C are sensitivity checks. The accepted full-estimate policy remains in place, and missing estimates and uncovered areas remain unfilled.

## Reproduce and inspect

```sh
source .venv/bin/activate
python -m rubbleloop.validation.road_debris .
python scripts/plot_de017.py .
python -m pytest -q
python -m pip check
git diff --check
```

The commands write `de017-road-lengths.json` and `de017-debris-sensitivity.json` under ignored `data/metadata/`. The five PNGs are in ignored `data/outputs/validation/`: `de017-road-lengths.png`, `de017-road-count-vs-length.png`, `de017-debris-crossing-cells.png`, `de017-debris-method-totals.png`, and `de017-debris-rules-zoom.png`.

All 94 tests, pip check, and whitespace checks passed. Before-and-after SHA-256 inventories matched for 151 files under `data/raw/` and `data/processed/`, including directory markers, the processed GeoPackage and GeoTIFF.
