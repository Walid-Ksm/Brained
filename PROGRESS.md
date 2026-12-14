# Project progress

The commit column records the latest implementation or evidence commit for each phase. Progress-only commits are tracked in Git history.

| Phase | Status | Branch | Last commit | Evidence | UNVERIFIED | Decisions or actions needed |
| --- | --- | --- | --- | --- | --- | --- |
| 0 · Mock and contracts | Complete | `phase-0-contract` | `1b4124a54630af99252d10de9d5ab3ed4b5dd148` | [Closure verification](docs/evidence/phase-0-closure.md), [OpenAPI](docs/api/mock-api.openapi.json) | Real authorization and recovery verified in Phase 4 | — |
| 1 · Geometry and measures | Complete | `phase-1-state` | `55b59b58808e1381d8a7b031492e82fbcd7e5b90` | [Verification](docs/evidence/phase-1.md) | Reference-case work covered one Task01 case | — |
| 2 · Viewer proof of concept | Complete. NiiVue selected | `phase-2-viewer` | `7a472385459db53e333120327cd83fc74b26a774` | [Comparison and timings](docs/evidence/viewer-poc.md), local screenshots in `data/viewer-poc-evidence/` | Authenticated delivery verified in Phase 5 | — |
| 3 · Segmentation and follow-up | Complete | `phase-3b-evaluation` | `8fc5f2aed42ffed777eddbb7829f8e196d91c07d` | [Hardware](docs/evidence/phase-3/inference.md), [48-case evaluation](docs/evidence/phase-3b/evaluation.md), [parity](docs/evidence/phase-3b/bundle-parity.md), [AWS cell](docs/evidence/phase-3b/aws-task01.md) | Hosted notebook download. Phase 4 verified MinIO through the live stack | No action required for the completed evaluation |
| 4 · Spring backbone | Complete | `phase-4-backbone` | `9acb8f4f019536c7b8cc0934e0be01e7a45b53c2` | [Roles](docs/evidence/phase-4-role-matrix.csv), [recovery](docs/evidence/phase-4-job-recovery.log), [latency](docs/evidence/phase-4-stage-latency.log) | None for local Compose acceptance; real services omit mock fault injection | — |
| 5 · Portals | Complete. Both production builds, Edge flows and 50 Python tests passed | `phase-5-portals` | `816d57469aa1d3b5c64dadc130c47c6f29eced95` | [Doctor upload](docs/evidence/phase-5/doctor-upload.png), [patient evolution](docs/evidence/phase-5/patient-evolution.png), local viewer screenshot in `data/phase-5/doctor-viewer.png` | Report publication verified in Phase 7a | — |
| 5b · Portal redesign | Complete. Both production builds and the Edge workflow passed | `phase-5b-ui` | `bec8bc4701d5baac9ba5ef480c8ee743011049fd` | [12 desktop captures](docs/evidence/ui/), [comparison](docs/ui-spec.md), [API gaps](docs/ui-gaps.md) | Desktop layouts verified at 1440 × 1000 | — |
| 6 · Classification | Complete. CPU training, live success and independent failure verified | `phase-6-classification` | `d4ef35faa0665d29a7d8880635b4492b68c02b00` | [Held-out metrics](docs/evidence/phase-6/metrics.csv), [confusion matrix](docs/evidence/phase-6/confusion-matrix.png), [provenance](docs/DATASETS.md#cheng-brain-tumor-dataset--phase-6) | Accuracy of automatic axial slice selection on full-volume uploads is unverified. Rerun `python ai/classification-service/train.py` for the Cheng slice benchmark (560 test slices from 46 patients) | — |
| 7a · Deterministic report | Complete. API, both portal builds and Edge publication passed, plus 50 Python, 4 Maven and 9 applicable real gateway contract tests | `phase-7a-report` | `c6a98d3cb6b82034d10593024c4eff23de8ca790` | [Report OpenAPI](docs/api/analysis.openapi.json), [live lifecycle check](tests/phase7a_e2e.py), [browser check](frontend/e2e.mjs) | None for local Compose and browser acceptance | — |

## Phase 3 checks for the local environment

- **UNVERIFIED hosted AWS download**. Open [the Block A notebook](notebooks/train_nnunet_kaggle.ipynb) in Kaggle or Colab with GPU and internet enabled. Run setup and the AWS cell. Expect `Fixed holdout: 48 cases` and `Task01 is ready at … (484 labeled cases).` Run the benchmark in the hosted runtime to measure GPU epoch time.

## Final autopilot

- **A · Training notebook** · Complete for static acceptance · `block-a-training-notebook` · all eight code cells compiled and the 48 IDs match the pinned digest · hosted execution UNVERIFIED as above.
- **B · Local RAG** · Complete · `block-b-rag` · [RAG grid](docs/evidence/phase-7b/rag-evaluation.csv), [MSD classifier](docs/evidence/phase-7b/msd-classifier.csv), [corpus](docs/rag-corpus.md). Live publication and deterministic fallback passed with host Ollama.
- **B · UNVERIFIED** · Bundled Ollama container setup. Follow README “Enable local report explanations”; set `EXPECT_RAG=1` and run `python -m tests.phase7b_e2e`. Expect `Narrative review and publication passed.`
- **C · Patient MRI viewer** · Complete · `block-c-patient-viewer` · [authorization check](tests/patient_viewer_e2e.py). Live Compose denied unpublished, cross-patient, and wrong-exam access. Both portal builds and Edge workflow passed.
- **D · Longitudinal demonstration** · Import verified · `block-d-longitudinal` · [LUMIERE provenance](docs/DATASETS.md#lumiere-longitudinal-demonstration--block-d). The dashboard accepted three automated volumes after a 5,029,007-byte range transfer. Python regression passed (60 tests).
- **E · nnU-Net backend** · Adapter and comparison implemented · `block-e-nnunet` · Trained inference and the 48-case comparison are UNVERIFIED until the trained export exists. Follow README “Use trained nnU-Net weights”; expect `comparison.csv` with 288 rows and `dice.png`.
