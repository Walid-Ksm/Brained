# Review of the three lowest whole-tumor Dice cases

Each figure shows the same axial FLAIR slice in four panels: image, expert mask, service prediction, and the official bundle prediction with its released window size. The slice is where the service and expert whole-tumor masks disagree most. For all three cases this was axial slice 59. All pretrained-model scores are **possibly optimistic**.

| Case | What the panels show | Most supported explanation |
| --- | --- | --- |
| [BRATS_078](../../../data/phase-3b/case-figures/BRATS_078.png) | The service shows a small edema patch and misses most of the reference extent and core. The released profile recovers much of that extent and adds some peripheral foreground. | The service window size drives the large miss. The peripheral disagreement persists with the released model profile. |
| [BRATS_337](../../../data/phase-3b/case-figures/BRATS_337.png) | The service captures a small central focus but leaves most of the surrounding edema unsegmented. The released profile restores the edema and more of the core, with some remaining extra foreground. | Primarily a window-size effect, with residual segmentation error in the released profile. |
| [BRATS_117](../../../data/phase-3b/case-figures/BRATS_117.png) | The service returns several small patches on this slice and misses the large expert-labeled non-enhancing region. The released profile recovers the main region, with residual boundary and subregion differences. | Primarily a window-size effect, with residual segmentation error in the released profile. |

The [controlled pipeline comparison](bundle-parity.md) supports the attribution because the official and service masks agree exactly once the relevant inference settings match. Visual review describes the observed pattern on the displayed slice. The reported region scores use the full 3D masks.

```powershell
python -m ai.evaluation.review_cases
```
