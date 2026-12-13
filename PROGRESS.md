# Project progress

The commit column records the latest implementation or evidence commit for each phase. Progress-only commits are tracked in Git history.

| Phase | Status | Branch | Last commit | Evidence | UNVERIFIED | Decisions or actions needed |
| --- | --- | --- | --- | --- | --- | --- |
| 0 · Mock and contracts | Complete | `phase-0-contract` | `1b4124a54630af99252d10de9d5ab3ed4b5dd148` | [Closure verification](docs/evidence/phase-0-closure.md), [OpenAPI](docs/api/mock-api.openapi.json) | Real authorization and restart recovery await Phase 4 | — |
| 1 · Geometry and measures | Complete | `phase-1-state` | `55b59b58808e1381d8a7b031492e82fbcd7e5b90` | [Verification](docs/evidence/phase-1.md) | Reference-case work covered one Task01 case | — |
| 2 · Viewer proof of concept | Complete. NiiVue selected | `phase-2-viewer` | `7a472385459db53e333120327cd83fc74b26a774` | [Comparison and timings](docs/evidence/viewer-poc.md), local screenshots in `data/viewer-poc-evidence/` | Authenticated delivery awaits Phase 4. The static browser checks passed | — |
| 3 · Segmentation and follow-up | Complete | `phase-3b-evaluation` | `8fc5f2aed42ffed777eddbb7829f8e196d91c07d` | [Hardware](docs/evidence/phase-3/inference.md), [48-case evaluation](docs/evidence/phase-3b/evaluation.md), [parity](docs/evidence/phase-3b/bundle-parity.md), [AWS cell](docs/evidence/phase-3b/aws-task01.md) | Live MinIO integration and hosted notebook download | No action required for the completed evaluation |
| 4 · Spring backbone | Complete | `phase-4-backbone` | `9acb8f4f019536c7b8cc0934e0be01e7a45b53c2` | [Roles](docs/evidence/phase-4-role-matrix.csv), [recovery](docs/evidence/phase-4-job-recovery.log), [latency](docs/evidence/phase-4-stage-latency.log) | None for local Compose acceptance; real services omit mock fault injection | — |
| 5 · Portals | Complete. Both production builds, Edge flows and 50 Python tests passed | `phase-5-portals` | `816d57469aa1d3b5c64dadc130c47c6f29eced95` | [Doctor upload](docs/evidence/phase-5/doctor-upload.png), [patient evolution](docs/evidence/phase-5/patient-evolution.png), local viewer screenshot in `data/phase-5/doctor-viewer.png` | Report publication awaits Phase 7a | — |
| 6 · Classification | Complete. CPU training, live success and independent failure verified | `phase-6-classification` | `d4ef35faa0665d29a7d8880635b4492b68c02b00` | [Held-out metrics](docs/evidence/phase-6/metrics.csv), [confusion matrix](docs/evidence/phase-6/confusion-matrix.png), [provenance](docs/DATASETS.md#cheng-brain-tumor-dataset--phase-6) | Accuracy of automatic axial slice selection on full-volume uploads is unverified. Rerun `python ai/classification-service/train.py` for the Cheng slice benchmark (560 test slices from 46 patients) | — |
| 7a · Deterministic report | Pending | Pending | — | — | — | — |

## Phase 3 checks for the local environment

- **UNVERIFIED MinIO**. Start an approved MinIO installation, create a private bucket, then set `SEG_S3_ENDPOINT`, `SEG_S3_BUCKET` and the standard AWS credential environment variables. Run `python -m uvicorn app:app --app-dir ai/segmentation-service --port 8101` and send the four aligned NIfTI files to `POST http://127.0.0.1:8101/api/v1/segmentations` using multipart fields `T1`, `T1CE`, `T2` and `FLAIR`. Expect HTTP 201 with `storage: "s3"` and the corresponding private object in the bucket.
- **UNVERIFIED hosted AWS download**. In Kaggle or Colab, set `HOLDOUT` in the setup cell, enable `DOWNLOAD_TASK01_FROM_AWS = True` in the optional cell and run it. Expect `Task01 is ready at … (484 labeled cases).` Stop there to verify download without training.
