# Official MONAI bundle comparison

The comparison ran MONAI's published `inference.json` on the RTX 3050 with the same pinned 0.5.4 checkpoint and same four source sequence files used for Phase 3b. The [released configuration](https://huggingface.co/MONAI/brats_mri_segmentation/blob/0.5.4/configs/inference.json) uses 240 × 240 × 160 windows. The service uses 96 × 96 × 96. The test harness supplies the MSD datalist in bundle channel order, disables shuffle and subprocess workers, and collects output paths. The released run kept the bundle's inference settings. All pretrained-model scores are **possibly optimistic**.

| Case | Service WT Dice | Released WT Dice | Released different voxels | Released whole-grid agreement | Released foreground label agreement | Matched ROI different voxels | All service settings matched |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BRATS_078 | 0.298 | 0.726 | 69,023 | 99.227% | 18.845% | 1 | 0 |
| BRATS_337 | 0.409 | 0.839 | 33,099 | 99.629% | 14.566% | 0 | 0 |
| BRATS_117 | 0.458 | 0.916 | 193,632 | 97.831% | 13.731% | 13 | 0 |

The whole-grid percentages include shared background. Foreground label agreement excludes voxels where both masks are background. The official labels were remapped from background 0, core 1, WT-only 2, and enhancing 4 to MSD IDs 0, 2, 1, and 3. Its writer left the spatial-units field unspecified, but the output dimensions and affine matched the millimetre reference grid for every case. The comparison uses original voxel positions without interpolation.

Changing the released workflow's window size alone accounts for virtually all disagreement. Disabling cuDNN benchmarking with that same 96-cubed ROI eliminated the remaining 1, 0, and 13 voxel differences while keeping GPU stitching. Matching the service's CPU stitching also gave exact agreement for all 8,928,000 voxels per case. The 48-case baseline uses the pre-existing ROI. These three released-profile reruns are diagnostic and do not change the evaluation profile or holdout.

- [Released profile](bundle-released-comparison.csv)
- [Matched ROI](bundle-matched-roi-comparison.csv)
- [Matched ROI with cuDNN benchmarking disabled](bundle-matched-roi-fixed-kernels-comparison.csv)
- [All service settings matched](bundle-service-settings-comparison.csv)

```powershell
python -m pip install pytorch-ignite==0.4.11
python -m ai.evaluation.compare_bundle --mode released --output docs/evidence/phase-3b/bundle-released-comparison.csv
python -m ai.evaluation.compare_bundle --mode matched-roi --output docs/evidence/phase-3b/bundle-matched-roi-comparison.csv
python -m ai.evaluation.compare_bundle --mode matched-roi-fixed-kernels --output docs/evidence/phase-3b/bundle-matched-roi-fixed-kernels-comparison.csv
python -m ai.evaluation.compare_bundle --mode service-like --output docs/evidence/phase-3b/bundle-service-settings-comparison.csv
```
