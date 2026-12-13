# Phase 3 evaluation

The smoke evaluation scores the fixed-holdout cases `BRATS_306`, `BRATS_087`, and `BRATS_353` against the distributed expert annotations. MONAI bootstrap metrics are **possibly optimistic** because the model and evaluation cohorts may overlap. The recorded smoke cases are the first three matches in the source archive order. See the [split and provenance](../../DATASETS.md).

- [Per-case metrics](evaluation-per-case.csv)
- [Summary metrics](evaluation-summary.csv)
- [Lowest observed whole-tumor Dice case](../../../data/phase-3/worst-observed-case.png)

Dice is 1 for two empty region masks and 0 when only one mask is empty. HD95 is the larger of the two directed 95th percentiles of nearest surface-voxel distances in millimetres. HD95 is undefined if either mask is empty. Relative volume error is the absolute volume difference divided by the reference volume and is undefined when the reference volume is zero. The CSV encodes undefined metrics as blank and the summary shows each metric's defined sample count.
