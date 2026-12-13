# Phase 3 verification

| Check | Result |
| --- | --- |
| Full pytest suite, including mock API contract over live HTTP | 45 passed on Python 3.12.7 |
| Real segmentation service over local HTTP | One MSD case returned HTTP 201, a mask on the input grid, provenance and three distance entries on both CPU and CUDA |
| MONAI held-out evaluation | Three cases scored against expert masks, with per-case and summary results reproduced from the saved predictions |
| Cloud nnU-Net notebook | JSON and Python syntax checked locally. Trainer declarations and planner flags verified against nnU-Net 2.6.4. Training is left to the selected cloud runtime |
| Storage | Local mask writing verified. The MinIO integration requires an existing private bucket. The two attempted image registries denied the pulls, and the standalone archive returned HTTP 410 |
| Git | The branch contains code, documentation, the holdout ID list and metric evidence. Raw data, case predictions and checkpoint files remain under ignored `data/` |

- [Inference measurements](inference.md)
- [Evaluation details](evaluation.md)
- [Notebook run steps](../../../README.md#run-nnu-net-on-kaggle-or-colab)
