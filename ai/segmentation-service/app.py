import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from typing import Annotated, Literal
from uuid import uuid4

import nibabel as nib
from fastapi import FastAPI, File, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ai.geometry import GeometryError
from ai.segmentation import DEFAULT_ROI, InferenceConfig, Segmenter


class RegionDistance(BaseModel):
    structure: str
    region: Literal["whole_tumor", "tumor_core", "enhancing_tumor"]
    distance_mm: float | None


class SegmentationResponse(BaseModel):
    mask_key: str
    storage: str
    provenance: dict
    distances_mm: list[RegionDistance]


def create_app(segmenter: Segmenter | None = None, output_dir: Path | None = None) -> FastAPI:
    if segmenter is None:
        raw_roi = os.getenv("SEG_ROI")
        roi = tuple(map(int, raw_roi.split(","))) if raw_roi else DEFAULT_ROI
        segmenter = Segmenter(InferenceConfig(os.getenv("SEG_DEVICE", "cpu"), roi))
    output_dir = output_dir or Path(os.getenv("SEG_OUTPUT_DIR", "data/phase-3/masks"))
    s3_endpoint = os.getenv("SEG_S3_ENDPOINT")
    s3_bucket = os.getenv("SEG_S3_BUCKET")
    app = FastAPI(title="Brain Tumor Segmentation", version="0.1.0", openapi_url="/api/v1/openapi.json")

    @app.exception_handler(GeometryError)
    async def invalid_geometry(_request, error):
        return JSONResponse(
            status_code=422, content={"error": error.code, "message": str(error), "details": {}}
        )

    @app.get("/api/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/v1/segmentations", status_code=201)
    def segment(
        T1: Annotated[UploadFile, File()],
        T1CE: Annotated[UploadFile, File()],
        T2: Annotated[UploadFile, File()],
        FLAIR: Annotated[UploadFile, File()],
    ) -> SegmentationResponse:
        with TemporaryDirectory() as work:
            staged = Path(work)
            images = {}
            for name, upload in zip(("T1", "T1CE", "T2", "FLAIR"), (T1, T1CE, T2, FLAIR), strict=True):
                filename = (upload.filename or "").lower()
                suffix = ".nii.gz" if filename.endswith(".nii.gz") else ".nii"
                if not filename.endswith((".nii", ".nii.gz")):
                    raise GeometryError("UNSUPPORTED_FORMAT", f"{name}: expected a NIfTI file.")
                path = staged / f"{name}{suffix}"
                with path.open("wb") as target:
                    shutil.copyfileobj(upload.file, target)
                try:
                    images[name] = nib.load(path)
                except (nib.filebasedimages.ImageFileError, OSError) as exc:
                    raise GeometryError("UNSUPPORTED_FORMAT", f"{name}: invalid NIfTI file.") from exc
            key = f"{uuid4()}.nii.gz"
            temporary_mask = staged / key
            provenance = segmenter.predict(images, temporary_mask)
            distances = provenance.pop("distances_mm")
            if s3_endpoint and s3_bucket:
                import boto3

                boto3.client("s3", endpoint_url=s3_endpoint).upload_file(str(temporary_mask), s3_bucket, key)
                storage = "s3"
            else:
                output_dir.mkdir(parents=True, exist_ok=True)
                shutil.move(temporary_mask, output_dir / key)
                storage = "local"
        return SegmentationResponse(mask_key=key, storage=storage, provenance=provenance, distances_mm=distances)

    return app


app = create_app()
