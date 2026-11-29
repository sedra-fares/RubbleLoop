# DE-013 — WorldPop Population Preprocessing

- Branch: `task/DE-013-worldpop-preprocessing`
- Date: 2026-11-30
- Status: Implementation and validation complete. Pull request review pending.
- Pull request: [DE-013 — WorldPop Population Preprocessing (#10)](https://github.com/sedra-fares/RubbleLoop/pull/10)

## Method

Verified the [DE-012 merge](https://github.com/sedra-fares/RubbleLoop/pull/9) and branched from updated `main` at `da24a1c`. Masked the configured WorldPop band to the saved Gaza boundary with Rasterio pixel-center inclusion (`all_touched=False`). The crop uses integer source-pixel offsets and is limited to the source extent. No source data were resampled or reprojected. The workflow writes a lossless LZW GeoTIFF to `data/processed/worldpop_gaza_2025.tif` and reopens it to verify its grid, format, mask, and every retained value against the source window.

The output is EPSG:4326, Float32, with NoData `-99999`. Its native pixel resolution is 0.00083333333° on both axes. The crop is `(0, 1149, 420, 450)` in column, row, width, height order. Its affine coefficients are `(0.00083333333, 0, 34.21833247646, 0, -0.00083333333, 31.595000209619982)`. The saved QGIS affine differs by about `1.1 × 10⁻¹⁸°` in the pixel coefficients, consistent with rounding. The origin and pixel alignment agree for direct comparison.

## Validation

| Metric | Source | Python and QGIS | All-touched sensitivity |
| --- | ---: | ---: | ---: |
| Dimensions | 1,627 × 1,599 | 420 × 450 | 420 × 450 |
| Total pixels | 2,601,573 | 189,000 | 189,000 |
| Valid pixels | 305,701 | 43,593 | 43,797 |
| Valid zero pixels | 795 | 603 | 604 |
| NoData pixels | 2,295,872 | 145,407 | 145,203 |
| Valid minimum | 0 | 0 | 0 |
| Valid maximum | 260.664886 | 260.664886 | 260.664886 |
| Valid sum | 5,540,459.997912 | 2,293,514.960959 | 2,295,499.592567 |

The independently processed raster matched the saved QGIS reference pixel by pixel. There were zero mask mismatches, zero differences across the 43,593 common valid values, and a maximum absolute difference of zero. The numbers also agree with the [historical comparison](DE-003-qgis-reference-preprocessing.md#worldpop-masking-and-alignment). All-touched inclusion adds 204 valid pixels and 1,984.631608 to the sum (about 0.08653%). The final output uses only pixel-center inclusion.

The saved Gaza boundary extends about 3.13 m south of the source raster edge at its furthest point. The outside area is about 7.95 m² geodesically. The output adds no pixels beyond the source extent. WorldPop values represent modelled population estimates and cannot verify current population or displacement counts.

## Reproduce and inspect

```sh
source .venv/bin/activate
python -m rubbleloop.preprocessing.worldpop .
python scripts/plot_spatial_validation.py . --worldpop
python -m pytest -q
python -m pip check
```

The plot command writes `de013-worldpop.png` and `de013-worldpop-south.png` under `data/outputs/validation/`. The population panels share a scale and distinguish NoData from valid zero. The difference panel reports mask and value differences separately. The southern zoom marks the source edge and the boundary beyond it. The GeoTIFF and images remain ignored by Git. All 73 tests passed, including three focused cases for clipping, masks, values, native-grid alignment, and the configured round-trip. Pip check found no broken requirements.
