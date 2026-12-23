# Brain Tumor Analysis Platform

**Work in progress.** EMSI student research prototype for brain MRI analysis. Educational use only. No clinical use. Use generated fixtures or approved public, anonymized data.

## Phase 0 mock API

The FastAPI mock exposes the provisional `/api/v1` contract and marks every domain response and error with `"mock": true`. A worker returns simulated measurements. Exams, jobs, and reviews reset on restart. Uploads validate four finite 3D NIfTI sequences on the same millimetre grid. The response includes dimensions, spacing, affine, checksum and a simulated storage key. Uploaded bytes are discarded after the request. Authentication, persistent jobs, and inference belong to later phases.

### Run locally in PowerShell

Run from the project directory with Python 3.11.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r services/mock-api/requirements.txt -r requirements-test.txt
.\.venv\Scripts\python.exe -m uvicorn mock_api.main:app --app-dir services/mock-api --host 127.0.0.1 --port 8000
```

Or run the mock in Docker.

```powershell
docker compose up --build --wait
```

Open the [interactive API docs](http://127.0.0.1:8000/api/v1/docs) or check [health](http://127.0.0.1:8000/api/v1/health).

### Try the workflow

1. Submit `POST /api/v1/exams` with multipart file fields `T1`, `T1CE`, `T2`, and `FLAIR`, plus text fields `patient_ref` and `exam_date` (YYYY-MM-DD). Each file can be `.nii` or `.nii.gz`.
2. Submit `POST /api/v1/analyses` with `{"exam_id": "<returned exam id>"}`. Poll `GET /api/v1/analyses/{id}` with the returned analysis ID.
3. Once processing is `COMPLETED`, submit `POST /api/v1/analyses/{id}/review` with `{"decision": "APPROVED"}` or `{"decision": "REJECTED"}`. An optional `comment` can accompany the decision.
4. Read `GET /api/v1/patients/{id}/evolution` using the same `patient_ref`. The series shows the latest completed result per exam and flags mixed segmentation model versions.

To exercise retry locally, start the server with `$env:MOCK_API_PROFILE = 'dev'` and send `X-Mock-Fail: true` when creating the analysis. After the job reports `FAILED`, `POST /api/v1/analyses/{id}/retry` requeues that analysis. The header has an effect only in the `dev` and `test` profiles.

The live-mock test runner enables a test profile and exercises simulated `FORBIDDEN` and `WORKER_RESTART` responses, plus mixed-model evolution. These controls are disabled in the default profile. Use `python -m tests.run_live_mock` from the project root after installing the mock, Phase 3 and test dependencies.

### Run tests and export OpenAPI

Keep the server running and use a second PowerShell terminal in the project directory.

```powershell
$env:API_BASE_URL = 'http://127.0.0.1:8000/api/v1'
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe services/mock-api/export_openapi.py
```

The HTTP contract suite generates its own synthetic NIfTI uploads. To run it against another implementation, set `API_BASE_URL` to that deployment's `/api/v1` URL and run `python -m pytest tests/contract` in the virtual environment. If the deployment requires authorization or a pre-existing patient, set `API_BEARER_TOKEN` to a test doctor's token and `API_PATIENT_REF` to an authorized test patient. Set `API_POLL_TIMEOUT` in seconds for a slower worker (default 30).

See the [exported OpenAPI](docs/api/mock-api.openapi.json), [dataset provenance](docs/DATASETS.md), and [Phase 0 verification](docs/evidence/phase-0.md).

## Phase 1 geometry and measurements

From the project directory, install the Phase 1 and test dependencies into the Python 3.11 virtual environment.

```powershell
.\.venv\Scripts\python.exe -m pip install -r ai/requirements-phase1.txt -r requirements-test.txt
.\.venv\Scripts\python.exe -m pytest tests/ai
```

Use the official [Task01 archive](https://msd-for-monai.s3-us-west-2.amazonaws.com/Task01_BrainTumour.tar) and keep it under `data/` if you download it. Extract the following three members if they are missing locally.

```powershell
tar -xf data/Task01_BrainTumour.tar -C data Task01_BrainTumour/dataset.json Task01_BrainTumour/imagesTr/BRATS_457.nii.gz Task01_BrainTumour/labelsTr/BRATS_457.nii.gz
.\.venv\Scripts\python.exe -m ai.inspect_task01 --case BRATS_457
```

The inspector validates the volume and mask grids, prints the shape, voxel spacing, affine, and units, and writes geometry JSON, volume and distance CSVs, and axial overlays to `data/phase-1/`. The `brain_surface` distance assumes skull-stripped, co-registered input. Supply one to three training case IDs after `--case`. See the [Phase 1 evidence](docs/evidence/phase-1.md).

## Phase 2 viewer proof of concept

From the project root, prepare the public sample and build the static viewer. The same FLAIR volume and expert mask are available in both viewers.

```powershell
.\.venv\Scripts\python.exe viewer-poc/prepare_demo.py
npm.cmd ci --prefix viewer-poc
npm.cmd run build --prefix viewer-poc
python -m http.server 4178 --bind 127.0.0.1 --directory viewer-poc/dist
```

Open the [local viewer](http://127.0.0.1:4178/). To run the browser checks, stop that static server and run `npm.cmd test --prefix viewer-poc`, which starts its own server and uses Microsoft Edge. See the [viewer comparison](docs/evidence/viewer-poc.md).

## Phase 3 segmentation and evaluation

Install the inference dependencies, then download `configs/inference.json` and `models/model.pt` from the [MONAI 0.5.4 bundle](https://huggingface.co/MONAI/brats_mri_segmentation/tree/0.5.4) into `data/models/brats_mri_segmentation/`, preserving the two subdirectories.

```powershell
.\.venv\Scripts\python.exe -m pip install -r ai/segmentation-service/requirements.txt
.\.venv\Scripts\python.exe -m ai.segmentation --case BRATS_457 --device cpu --roi 96 96 96 --output data/phase-3/smoke/BRATS_457.nii.gz
.\.venv\Scripts\python.exe -m ai.evaluation.run --case BRATS_306 BRATS_087 BRATS_353 --infer --device cpu --roi 96 96 96
```

Choose `--device cuda` with a CUDA-enabled PyTorch build. Insufficient free GPU memory triggers a logged fallback. The evaluation command requires the corresponding training images and expert masks under `data/Task01_BrainTumour/`. See [inference measurements](docs/evidence/phase-3/inference.md) and [evaluation evidence](docs/evidence/phase-3/evaluation.md).

Run the internal FastAPI service with `python -m uvicorn app:app --app-dir ai/segmentation-service --port 8101`. Send four separate NIfTI files to `POST /api/v1/segmentations` as `T1`, `T1CE`, `T2`, and `FLAIR`. The defaults are CPU, ROI `96,96,96`, and local mask storage under `data/phase-3/masks/`. Configure `SEG_DEVICE`, `SEG_ROI`, and `SEG_OUTPUT_DIR` as needed. Set `SEG_S3_ENDPOINT` and `SEG_S3_BUCKET` with standard AWS credential environment variables to write to an existing private MinIO bucket.

### Run nnU-Net on Kaggle or Colab

1. Open [the notebook](notebooks/train_nnunet_kaggle.ipynb) in Kaggle or Colab with a GPU accelerator and internet access. The setup writes the 48 fixed holdout IDs to the runtime.
2. Run the AWS download, filtering and planning cells in order. Leave `CONFIG = "3d_fullres"` or set it to `"2d"` before planning. [AWS Open Data](https://registry.opendata.aws/msd/)
3. Run **Step 1** to print the GPU and fastest measured epoch from the five-epoch benchmark.
4. Run **Step 2A** for `3d_fullres` or **Step 2B** for `2d`. The selected cell trains fold 0 using the verified 50-epoch trainer.
5. Run **Export**. Download the printed ZIP from the runtime file browser and keep its printed SHA-256 with it.

## Phase 4 local services

Run from the project root with Java 21 and Docker Compose. Create local-only credentials once and keep `.env` untracked.

```powershell
if (!(Test-Path .env)) {
  'DEMO_PASSWORD','WORKER_CLIENT_SECRET','DB_PASSWORD','MINIO_ROOT_PASSWORD' |
    ForEach-Object { "$_=$([guid]::NewGuid().ToString('N'))" } |
    Set-Content .env -Encoding utf8
}
mvn.cmd -f services/pom.xml package
docker compose --profile phase4 build gateway patient imaging analysis dashboard segmentation minio
docker compose --profile phase4 up --wait --no-build gateway
python -m tests.phase4_e2e roles
python -m tests.phase4_e2e recovery
python -m tests.phase4_e2e full
```

The gateway listens on `127.0.0.1:8080` and Keycloak on `localhost:8180`. Users `doctor-a`, `doctor-b`, `patient-a`, `patient-b`, and `admin` use `DEMO_PASSWORD` from `.env`. The full test consumes the downloaded MONAI bundle and the public Task01 `BRATS_457` image. It checks login, upload, persistent processing, result, review, dashboard and audit.

## Run the doctor and patient portals

With the Compose stack running, install the frontend dependencies from the project root using `npm.cmd --prefix frontend ci`. Open two terminals and run one command in each:

```powershell
npm.cmd --prefix frontend run dev -w @brained/doctor
npm.cmd --prefix frontend run dev -w @brained/patient
```

Open the [doctor portal](http://127.0.0.1:3100) as `doctor-a` and the [patient portal](http://127.0.0.1:3200) as `patient-a`. Both use the local Keycloak demo accounts.

To verify the production builds and browser flow with Microsoft Edge installed, run `python -m tests.phase4_e2e full` to seed the sample before running:

```powershell
npm.cmd --prefix frontend run build:doctor
npm.cmd --prefix frontend run build:patient
npm.cmd --prefix frontend test
```

## Train and run the Cheng classifier on CPU

Use Python 3.11 in an activated virtual environment. The download verifies the publisher checksums and the holdout assigns each patient to exactly one partition.

```powershell
python -m pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r ai/classification-service/requirements.txt h5py matplotlib
python ai/classification-service/download.py
python ai/classification-service/train.py
$env:CLASSIFICATION_URL='http://classification:8102'
mvn.cmd -f services/pom.xml -pl analysis-service -am package
docker compose --profile phase4 --profile phase6 build analysis classification
docker compose --profile phase4 --profile phase6 up --wait --no-build gateway classification
```

New analyses use the independent T1CE classifier when `CLASSIFICATION_URL` is set. Its score is the raw output for the chosen class, and a classifier failure leaves successful segmentation results available.

The mask-guided slice experiment is available with `CLASSIFIER_MASK_GUIDED=true` in the analysis service environment. It uses the predicted mask to select the largest lesion slice and crop the lesion with a one-bounding-box margin per side. The development and held-out evaluation found lower accuracy, so the existing central-slice path remains the default. The portal displays an out-of-domain warning. See [Block J provenance](docs/DATASETS.md#block-j--mask-guided-classification-experiment).

## Publish a deterministic report

After rebuilding and starting the analysis service, open a completed analysis in the doctor portal and select **Ouvrir le rapport**. Approve the analysis in **Examens** before selecting **Publier le rapport**. The patient can open the published report under **Rapports**. The report keeps the measurements, model versions, and review status captured at publication.

Run `python -m tests.phase7a_e2e` against local Compose to verify draft access, approval, publication, patient ownership, and the audit event using a synthetic exam.

### Enable local report explanations

```powershell
$env:RAG_URL='http://rag:8103'
mvn.cmd -f services/pom.xml -pl analysis-service -am package
docker compose --profile phase4 --profile rag up -d --build gateway rag
docker compose exec ollama ollama pull qwen2.5:0.5b-instruct
docker compose exec ollama ollama pull bge-m3:567m-fp16
```

When using Docker GPU segmentation, include `-f docker-compose.yml -f docker-compose.gpu.yml --profile gpu` in the Compose commands above. Ollama remains CPU-only, following its [Docker CPU deployment documentation](https://docs.ollama.com/docker).

With the GPU stack, Ollama and the demo MRI available, run `python -m tests.docker_rag_e2e` to verify publication, abstention and the stopped-Ollama fallback. The test writes latency and cgroup peak memory to `docs/evidence/block-i-rag.csv`.

In any patient dossier in the doctor portal, open **Rapports**, choose **Mesure du volume** or **Suivi longitudinal**, then select **Préparer l’explication (RAG)**. A completed unpublished report accepts the reviewed explanation for publication. For a published report or a dossier without a completed exam, the explanation is a consultation-only preview. Longitudinal explanations abstain when Imaging has fewer than two exams. When retrieval or generation fails, the structured report can still be published.

### Load the LUMIERE demonstration series

With the local Compose stack running, use `python -m ai.evaluation.lumiere --publish`. Sign in as `doctor-a`, open `patient-lumiere-demo` and choose **Évolution**. The importer requests only three released automated volume records and the ZIP directory. If your network blocks byte ranges, download the [official archive](https://doi.org/10.6084/m9.figshare.21249516.v1) to `data/` and pass `--archive data/Imaging-v202211.zip`.

### Use trained nnU-Net weights

Save the notebook export as `data/weights/nnunet.zip`. In PowerShell, set these variables using the checksum printed by the notebook and the trained configuration:

```powershell
$env:SEG_NNUNET_SHA256='<printed SHA-256>'
$env:SEG_NNUNET_CONFIG='3d_fullres'
$env:SEG_BACKEND='nnunet'
$env:INSTALL_NNUNET='true'
$env:SEGMENTATION_TIMEOUT_SECONDS='1800'
$env:WORKER_STALE_SECONDS='2100'
docker compose --profile phase4 up -d --build segmentation
python -m pip install nnunetv2==2.6.4
python -m ai.evaluation.compare_nnunet
```

The comparison also needs the pinned MONAI bundle and local MSD test inputs under `data/`. It writes 48 cases × 3 regions × 2 models to `docs/evidence/phase-3/nnunet-comparison/comparison.csv` and a Dice figure. Both comparison runs use CPU.

For the existing Phase 3b GPU baseline, reuse its recorded predictions and timing provenance and evaluate the trained model with CUDA when available:

```powershell
$env:SEG_DEVICE='cuda'
python -m ai.evaluation.compare_nnunet --monai-predictions data/phase-3b/predictions
```

The trained-model predictions are cached under ignored `data/nnunet-comparison/`, so an interrupted comparison can continue. The comparison CSV records the effective inference device for each case.

The Compose backend uses CPU inference by default. The longer configurable analysis timeout above allows the CPU path to complete. Rebuild and restart the analysis service with these settings when switching the deployed model.

### GPU deployment (Windows, RTX 3050)

Docker Desktop GPU passthrough requires the WSL 2 engine and a compatible NVIDIA driver. Verify it using the [Docker GPU support instructions](https://docs.docker.com/desktop/features/gpu/). The optional GPU profile uses the pinned CUDA 12.8 PyTorch wheels and keeps the original CPU profile available.

```powershell
docker compose -f docker-compose.yml -f docker-compose.gpu.yml --profile phase4 --profile gpu up -d --wait --build gateway
```

Use the same Compose file arguments when stopping this mode. Ollama's Docker service is CPU-only and segmentation jobs are serialized.

For native Windows GPU inference, install dependencies into a Python environment with the CUDA 12.8 PyTorch wheels:

```powershell
python -m pip install torch==2.7.1 torchvision==0.22.1 --index-url https://download.pytorch.org/whl/cu128
python -m pip install -r ai/segmentation-service/requirements.txt nnunetv2==2.6.4
docker compose --profile phase4 build segmentation minio
docker compose -f docker-compose.yml -f docker-compose.host.yml --profile phase4 up -d --wait --build gateway
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/start-segmentation-host.ps1
```

The last command stays open in its own terminal. It uses the existing ignored `.env` and serves the authenticated segmentation API via `host.docker.internal:8101`. MinIO is exposed to the host on loopback only. Start the host service before submitting an analysis.

### Demo and troubleshooting

- For the isolated final PFA demo, run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/demo.ps1`. The script uses real cached public predictions, separate demo accounts and separate volumes. Use `-Cpu -NoRag` for the precomputed fallback and `-Reset` to create a fresh isolated project while retaining the old volumes. Follow [the demo script](docs/demo-script.md) for the doctor and patient workflows.

- Build the Java services and start Compose using **Phase 4 local services** above. With the MONAI checkpoint installed, run `python -m tests.hardening_e2e --demo-only` to publish a synthetic exam. Open `patient-demo-a` and select the exam dated 10 April 2025. To exercise a real local segmentation outage and retry, run `python -m tests.hardening_e2e` without the flag.
- If Compose cannot reach the Docker engine, start Docker Desktop and check `docker info`. If a service is unhealthy, inspect `docker compose --profile phase4 ps` and `docker compose logs --tail 40 <service>`.
- If a portal cannot sign in, confirm Keycloak is healthy at `http://localhost:8180` and use the local `DEMO_PASSWORD`. Rebuild analysis and imaging if the frontend serves contracts newer than the running containers.
- If a worker reports `SEGMENTATION_FAILED`, check that the selected weights are present under `data/` and their digest matches. Once the service is healthy, retry the failed analysis from the doctor portal.
