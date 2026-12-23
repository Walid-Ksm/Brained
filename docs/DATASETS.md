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

## MONAI BraTS MRI segmentation bundle

The Phase 3 bootstrap uses MONAI's `brats_mri_segmentation` **0.5.4**, licensed under **Apache-2.0**. The bundle metadata and inference configuration describe aligned MRI with 1 mm isotropic spacing, four float32 input channels in order `T1c, T1, T2, FLAIR`, and three sigmoid-thresholded output channels in order `TC, WT, ET`. The inference patches have spatial dimensions divisible by 8. The model identifies BraTS 2018 as its source data. [Licence](https://huggingface.co/MONAI/brats_mri_segmentation/blob/0.5.4/LICENSE) · [Metadata](https://huggingface.co/MONAI/brats_mri_segmentation/blob/0.5.4/configs/metadata.json) · [Inference configuration](https://huggingface.co/MONAI/brats_mri_segmentation/blob/0.5.4/configs/inference.json)

Checkpoint `models/model.pt` from release 0.5.4 has SHA-256 `860ccb3f1c21c99d0410ad8a1ac4ef6b8fab60cec0a503b0ba42675741a750ae`. The checkpoint stays under ignored `data/`.

The bundle input order reads MSD fourth-axis indices **2, 1, 3, 0** for `T1CE, T1, T2, FLAIR`. The bundle's channel definitions identify indices 0, 1, and 2 as TC, WT, and ET. After sigmoid and a 0.5 threshold, label conversion uses the precedence in the published inference configuration. ET wins over TC, and TC wins over WT. The stored mask uses the project's MSD IDs, where ET is 3, TC outside ET is 2, WT outside TC and ET is 1, and all remaining voxels are 0. Precedence includes any predicted child voxel in its parent region when the channels disagree.

| API region name | Mask labels |
| --- | --- |
| `whole_tumor` (WT) | 1, 2, 3 |
| `tumor_core` (TC) | 2, 3 |
| `enhancing_tumor` (ET) | 3 |

Preprocessing version `msd-monai-nonzero-v1` applies float32, channel-wise normalization to nonzero voxels on the supplied 1 mm grid. Sliding-window inference defaults to a 96 × 96 × 96 ROI, window batch size 1, and overlap 0.5. The mask is written on the original grid. CUDA windows use mixed precision with CPU aggregation. The configured ROI and device, effective device, and checkpoint checksum are recorded for each run.

## Phase 3 holdout and overlap

The [fixed Task01 holdout](../ai/evaluation/msd_task01_holdout.txt) contains 48 of 484 training cases (9.9%). The list ranks the dataset manifest IDs by SHA-256 of `msd-task01-holdout-v1:<case ID>`, excluding the existing feasibility case `BRATS_457`, and takes the first 48. The 436 other cases supply nnU-Net planning, benchmarking, training, and internal fold validation. The holdout is frozen for this project and excluded from each of those steps.

**MONAI bootstrap metrics are possibly optimistic.** The MSD paper describes Task01 as a subset of BraTS 2016 and 2017. The MONAI metadata names BraTS 2018 as its model data source, and a published analysis reports that the 2017 and 2018 challenges shared the 285 training cases. Exact patient-level intersection with these MSD aliases and the released checkpoint was not established. The three-case smoke evaluation is scoped to pipeline verification. [MSD dataset paper](https://arxiv.org/html/1902.09063#Sx2.SSx1.SSSx1) · [BraTS 2017–2018 cohort comparison](https://pmc.ncbi.nlm.nih.gov/articles/PMC6700294/) · [Bundle metadata](https://huggingface.co/MONAI/brats_mri_segmentation/blob/0.5.4/configs/metadata.json)
## Cheng brain tumor dataset · Phase 6

Jun Cheng published 3,064 contrast-enhanced T1 MRI slices from 233 patients. DataCite records **CC BY 4.0** for version 8. The publisher README defines `cjdata.PID` as the patient identifier and `cjdata.label` as 1 for meningioma, 2 for glioma, and 3 for pituitary tumor. The CNN receives the full two-dimensional image from `cjdata.image`. All three classes contain tumors. [Figshare v8](https://doi.org/10.6084/m9.figshare.1512427.v8) · [DataCite rights metadata](https://api.datacite.org/dois/10.6084/m9.figshare.1512427.v8) · [Publisher README](https://ndownloader.figshare.com/files/51340418)

The training script groups slices by `cjdata.PID` and reserves a stratified 20% patient holdout using seed 462. It rejects exact image duplicates across the split and retains the patient assignments locally under `data/`. Evaluation is at slice level within held-out patients. The calibration error uses 10 bins and softmax confidence for evaluation. The API returns the winning class and its raw logit as a score.

The standalone classifier uses preprocessing `cheng-t1ce-minmax-64-v1`, with per-slice min-max scaling and bilinear resizing to 64 × 64. The service selects the middle axial slice of the canonical T1CE NIfTI volume and runs inference on CPU. The dataset evaluates selected 2D images that contain tumors. Performance on the automatically selected middle slice of an uploaded volume remains unverified.

The `cheng-t1ce-cnn` checkpoint (version `1.0.0`) was trained on CPU for 12 epochs with Adam, learning rate 0.001, batch size 64, seed 462 and cross-entropy loss. Its SHA-256 is `efd8bb5b8a1ccf788a7f2acb2070478e047fe6cf2c994570e5aa48e08d92c6c5`. The split contained 187 training and 46 held-out patients (2,504 and 560 slices). [Metrics](evidence/phase-6/metrics.csv) · [Confusion matrix](evidence/phase-6/confusion-matrix.png)
## Local narrative models · Block B

| Candidate | Licence and model page | Local Ollama weights | Language coverage |
| --- | --- | --- | --- |
| Qwen2.5 0.5B Instruct | [Apache-2.0](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct) | [398 MB, Q4_K_M](https://ollama.com/library/qwen2.5:0.5b-instruct) | French is among the publisher’s supported languages |
| Qwen2.5 1.5B Instruct | [Apache-2.0](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) | [986 MB, Q4_K_M](https://ollama.com/library/qwen2.5:1.5b-instruct) | French is among the publisher’s supported languages |
| BGE-M3 | [MIT](https://huggingface.co/BAAI/bge-m3) | [1.2 GB, FP16](https://ollama.com/library/bge-m3:567m-fp16) | Multilingual retrieval, including French |
| all-MiniLM-L6-v2 | [Apache-2.0](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) | [46 MB](https://ollama.com/library/all-minilm:22m) | English candidate |

The local pipeline defaults to Qwen2.5 0.5B and BGE-M3. It uses CPU inference, temperature zero, original English excerpts and separately labelled French translations, and constrained citation selection. Application code inserts all report measurements. Longitudinal-response retrieval requires at least two imaging-service exams; see the [citation audit](rag-corpus.md).

### Cheng classifier on Task01

The deployed classifier chose the center axial T1CE slice automatically for each of the 48 fixed MSD holdout volumes. It predicted glioma for **17/48 (35.4%)**, meningioma for **31/48**, and pituitary tumor for **0/48**. This is external glioma recall for the automatic slice pipeline. All reference cases are gliomas, so the test supplies no estimate of specificity or three-class accuracy. [Case results and weights provenance](evidence/phase-7b/msd-classifier.csv)
The local evaluation loaded these Ollama manifests: Qwen 0.5B `a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67`, Qwen 1.5B `65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b`, and BGE-M3 `7907646426070047a77226ac3e684fbbe8410524f7b4a74d02837e43f2146bab`. Index collections include the corpus and embedding manifest digest in their names.

The original paraphrase-based development evaluation is preserved as historical evidence. The audited excerpt-based rerun uses 29 cases per model, with exam-count gating and exact translation support checks. It measures evidence selection, not clinical performance or open-ended generation. [Original results](evidence/phase-7b/rag-evaluation.csv) · [Audited results](evidence/phase-7b/rag-extract-evaluation.csv)

## LUMIERE longitudinal demonstration · Block D

The CC0 Figshare v1 imaging release contains the 32,565,467,707-byte Imaging-v202211.zip. The importer reads the ZIP64 directory and three DeepBraTumIA volume JSON members via verified HTTP 206 ranges. The public source subset was Patient-001 at weeks 0, 44 and 56. The released Necrotic_NonEnhancing, Enhancing_Core and Edema_Compartment volumes were summed and converted from mm³ to cm³ (73.501, 37.4 and 5.994). These measurements come from automated segmentations. Week offsets use a demonstration calendar origin, and the series is used solely to demonstrate the dashboard. [Archive v1](https://doi.org/10.6084/m9.figshare.21249516.v1) · [Publisher README](https://doi.org/10.6084/m9.figshare.21266241) · [Dataset paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC9755255/)

## Trained nnU-Net Task01 model

The Kaggle export `data/weights/nnunet.zip` has SHA-256 `781da08a431d389000b0369efb5b296a25e2a753dfc193a209a6f3e38339fe89`, matching the notebook output; the ZIP passed CRC validation. It contains the nnU-Net v2.6.4 `nnUNetTrainer_50epochs` 3D full-resolution fold 0 final checkpoint and plans. The exported dataset metadata specifies FLAIR, T1w, t1gd (T1CE), and T2w in channel order, with 436 eligible training/validation cases. The 88 exported internal-validation case identifiers are disjoint from the fixed 48-case external holdout. The archive's internal validation summary records mean foreground label Dice 0.718752 (edema 0.813858, non-enhancing tumor 0.609912, enhancing tumor 0.732486). These label-level internal scores are distinct from the nested-region holdout comparison.

The benchmark archive contains the Tesla T4 result of 212.9738 seconds for the fastest epoch. The backend validates alignment, uses the original training plans, and writes the mask on the native input grid, with preprocessing identifier `nnunet-plans-native-nifti-v1`.

## Block J · Mask-guided classification experiment

The original Cheng CNN weights and training split were reused. From the 187 training patients, 38 were selected by a fixed seeded hash order for development selection. The weights had previously seen these patients, so this development score is optimistic. The 46 held-out Cheng patients and all 48 fixed MSD cases were excluded from parameter selection. Cheng `cjdata.tumorMask` supplies the annotated 2D lesion area; MSD Task01 `dataset.json` defines channel 2 as `t1gd` (T1CE), and the trained nnU-Net predictions supply the 3D masks.

Candidates ranked slices by foreground area, used k in {1,3,5}, and cropped the tumor bounding box with a fractional margin per side in {0.25,0.5,1.0}, clipped to the image. Each crop used the original min-max normalization and bilinear resize to 64×64. Raw logits were averaged across selected slices. The development selection was k=1 and margin 1.0, with macro F1 0.471, compared with 0.975 for full-slice mean aggregation on the development patients. This configuration was frozen before evaluation.

On 46 Cheng holdout patients, full-slice mean aggregation gave accuracy 0.870 and macro F1 0.877; mask top-k gave 0.457 and 0.461. On the 48 all-glioma MSD volumes, central axial selection predicted 17 glioma, 31 meningioma and zero pituitary tumors; mask top-k predicted 11 glioma, 32 meningioma and five pituitary tumors. This external cohort estimates glioma recall only. No model was retrained and no MSD reference labels were used to select parameters. The mask-guided path is opt-in (`CLASSIFIER_MASK_GUIDED=true`, preprocessing `cheng-t1ce-mask-topk-v2`), while central selection remains the deployed default because of the observed degradation. [Cheng development and held-out results](evidence/block-j-cheng.csv) · [MSD predictions](evidence/block-j-msd.csv)
