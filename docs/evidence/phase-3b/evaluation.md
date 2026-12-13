# Phase 3b evaluation

The expanded evaluation uses the fixed 48-case MSD Task01 holdout, the pinned MONAI 0.5.4 checkpoint, the RTX 3050 Laptop GPU, PyTorch 2.7.1+cu128, and the existing service settings of 96 × 96 × 96 windows and 0.5 overlap. All 48 predictions used CUDA. No evaluation case was used to select inference settings. Every pretrained-model score is marked **possibly optimistic** because the BraTS cohorts may overlap. [Dataset provenance](../../DATASETS.md)

The lowest cases are ranked by whole-tumor Dice, with the case ID breaking ties. Expert labels and the saved service masks are compared on the original grid. Both empty regions receive Dice 1. HD95 is undefined when either mask is empty. Relative volume error is undefined when the reference is empty. CSV cells for undefined metrics are blank.

The warning is carried in the `interpretation` column of every evaluation and comparison CSV row and is printed on the boxplot and case figures. The exact patient overlap is unknown. The released-profile reruns cover the three selected cases and do not provide a 48-case estimate for that profile.

- [Per-case metrics](evaluation-per-case.csv)
- [Summary metrics](evaluation-summary.csv)
- [Dice boxplot](dice-by-region.png)

Run from the project directory with a CUDA build of PyTorch and the evaluation plotting dependencies. The command requires all 48 training image and mask pairs in the local MSD directory.

```powershell
python -m pip install -r ai/requirements-phase3.txt -r ai/evaluation/requirements-plot.txt
python -m ai.evaluation.run --all-held-out --infer --device cuda --require-cuda --predictions data/phase-3b/predictions --output docs/evidence/phase-3b --dice-boxplot docs/evidence/phase-3b/dice-by-region.png --figure data/phase-3b/worst-case.png
```
