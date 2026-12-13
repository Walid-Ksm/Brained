# Phase 1 verification

The feasibility run loaded one paired training case, `BRATS_457`, from the official Task01 archive. The packed MRI was `240 × 240 × 155 × 4`. Its four 3D channels and expert ground-truth mask shared a `240 × 240 × 155` grid, identity affine and `1 × 1 × 1 mm` spacing. The image header codes the fourth-axis unit as seconds, while the dataset metadata identifies four MRI modalities on that axis. The inspector uses the metadata for channel meaning and the spatial header fields for measurements. [Dataset provenance](../DATASETS.md)

The overlay uses FLAIR and the expert mask at the slice with the largest foreground area, canonical axial index 52 using zero-based indexing. The measurements were computed from the supplied expert annotation. The diameter is the largest 3D distance between foreground voxel centers.

| Check | Result |
| --- | --- |
| Phase 1 geometry and measurement tests | 23 passed, including six distance and brain-surface tests |
| Full regression suite with HTTP contracts against a live Uvicorn server | 35 passed in pytest on Python 3.12.7 |
| Reference-case cross-check | Independent voxel counts matched the CSV, the overlay slice had maximal foreground area, and the PNG passed file verification |
| Git ignore check | Source data and case-derived files were ignored |

Locally generated evidence is under gitignored `data/phase-1/`.

- [Geometry and diameter](../../data/phase-1/BRATS_457-geometry.json)
- [Per-label and union volumes](../../data/phase-1/volumes.csv)
- [Expert-mask overlay](../../data/phase-1/BRATS_457-overlay.png)
- [Brain-surface distance table](../../data/phase-1/distances.csv)
- [Nearest-point figure](../../data/phase-1/BRATS_457-brain-surface.png)

## Brain-surface distance

`brain_surface` assumes skull-stripped, co-registered input. It combines the nonzero voxels from all four sequences, fills enclosed 3D holes, and takes the inner boundary of voxels with a face adjacent to background or the edge of the array. After reorienting the shared grid to canonical RAS, the Euclidean distance transform uses spacing in millimetres. An empty tumor or structure mask gives an undefined distance, written as a blank in the CSV. Oblique and sheared grids are rejected.

In `BRATS_457`, the nearest tumor voxel and surface voxel coincide at canonical RAS index `(52, 114, 51)`, giving **0.000 mm**. An independent check verified that the voxel has expert edema label 1 and borders exterior zero-signal background. The distance figure uses axial slice 51. Its concentric rings mark the coincident endpoints of the zero-length line.
