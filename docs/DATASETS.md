# Dataset and model provenance

Phase 0 uses generated, all-zero NIfTI test fixtures and fixed mock measurements. No external dataset, model, or weights are used.

## Medical Segmentation Decathlon Task01 BrainTumour

The Task01 archive contains the BraTS 2016–2017 subset distributed by the Medical Segmentation Decathlon. The archive's `dataset.json` identifies the dataset as `BRATS`, quotes release `2.0 04/05/2018`, and lists the licence as **CC BY-SA 4.0 International**. The AWS Open Data Registry confirms the licence. The dataset paper documents expert neuroradiologist approval of the reference annotations. [Official archive](https://msd-for-monai.s3-us-west-2.amazonaws.com/Task01_BrainTumour.tar) · [AWS registry](https://registry.opendata.aws/msd/) · [Dataset paper](https://arxiv.org/abs/1902.09063)

The metadata was read directly from the official archive using an HTTP range request. The SHA-256 of the unmodified `dataset.json` is `77f38db2fcf1a39ad4923f482f30c948cc7349fa7823cd307ceb3145adb81412`.

| Fourth-axis index | Name in `dataset.json` | Project sequence |
| ---: | --- | --- |
| 0 | `FLAIR` | `FLAIR` |
| 1 | `T1w` | `T1` |
| 2 | `t1gd` | `T1CE`, gadolinium contrast-enhanced T1 |
| 3 | `T2w` | `T2` |

| Label ID | Definition in `dataset.json` |
| ---: | --- |
| 0 | background |
| 1 | edema |
| 2 | non-enhancing tumor |
| 3 | enhancing tumour |

The metadata specifies one 4D NIfTI image per case. The fourth axis is interpreted as modalities according to `dataset.json`. The matching `labelsTr` file contains one 3D expert ground-truth label map. Whole-region volume uses the union of labels 1, 2, and 3, including edema.

The source split has 484 matched `imagesTr`/`labelsTr` cases and 266 `imagesTs` cases without distributed reference masks. Phase 1 inspects only `BRATS_457` from `imagesTr` and `labelsTr`, selected as the first training entry in the shipped manifest. It is a feasibility case, with no training, validation split, or accuracy evaluation. The image, reference mask, original metadata, and case-derived outputs live in gitignored `data/`. Phase 1 uses no model or weights.

The Task01 methods report that the released scans were skull-stripped with manual refinements and co-registered to SRI24. The `brain_surface` measure assumes skull-stripped, co-registered input and derives its reference mask from the four input sequences. [Task01 preparation methods](https://arxiv.org/html/1902.09063#Sx2.SSx1.SSSx1)
