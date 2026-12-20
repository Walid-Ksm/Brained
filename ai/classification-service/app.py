"""Internal CPU inference for the independent Cheng slice classifier."""

from functools import lru_cache
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
import nibabel as nib
import numpy as np
from pydantic import BaseModel
import torch

from model import (
    ChengClassifier, NAME, PREPROCESSING, VERSION, MASK_PREPROCESSING, MASK_VERSION,
    TOP_K, CROP_MARGIN, axial_planes, crop_masked_slice, classify_prepared,
)

app = FastAPI(title="Brain Tumor Classification", version=VERSION, openapi_url="/api/v1/openapi.json")
issuer = os.getenv("OIDC_ISSUER", "http://localhost:8180/realms/brained")
jwks = jwt.PyJWKClient(os.getenv("OIDC_JWKS", issuer + "/protocol/openid-connect/certs"), timeout=5)
audience = os.getenv("OIDC_AUDIENCE", "brained")
bearer = HTTPBearer(auto_error=False)


class Classification(BaseModel):
    tumor_type: str
    score: float
    model: str
    version: str
    preprocessing_version: str
    weights_sha256: str


def require_worker(
    credential: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> None:
    if credential is None:
        raise HTTPException(401, "Valid bearer token required.")
    try:
        token = credential.credentials
        claims = jwt.decode(token, jwks.get_signing_key_from_jwt(token).key, algorithms=["RS256"],
                            issuer=issuer, audience=audience, options={"require": ["exp", "sub"]})
    except jwt.PyJWTError as error:
        raise HTTPException(401, "Valid bearer token required.") from error
    roles = claims.get("realm_access", {}).get("roles", [])
    if claims.get("azp") != "analysis-worker" or "PROCESSOR" not in roles:
        raise HTTPException(403, "Only the analysis worker may classify an exam.")


@app.exception_handler(HTTPException)
async def http_error(_request, error):
    code = {
        401: "UNAUTHORIZED", 403: "FORBIDDEN", 413: "UPLOAD_TOO_LARGE",
        422: "INVALID_INPUT", 503: "CLASSIFIER_UNAVAILABLE",
    }.get(error.status_code, "INVALID_REQUEST")
    return JSONResponse(status_code=error.status_code,
                        content={"error": code, "message": error.detail, "details": {}})


@lru_cache(maxsize=1)
def load_model():
    path = Path(os.getenv("CLASSIFIER_WEIGHTS", "data/models/cheng-t1ce-cnn.pt"))
    try:
        with path.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
            stream.seek(0)
            state = torch.load(stream, map_location="cpu", weights_only=True)
        if (state["version"], state["preprocessing"]) != (VERSION, PREPROCESSING):
            raise ValueError("Incompatible classifier provenance")
        model = ChengClassifier()
        model.load_state_dict(state["state_dict"])
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        raise HTTPException(503, "Classifier weights are unavailable or incompatible.") from error
    torch.set_num_threads(2)
    return model.eval(), checksum


@app.get("/health")
@app.get("/api/v1/health")
def health() -> dict[str, str]:
    load_model()
    return {"status": "ok"}


def save_upload(upload, directory, name):
    suffix = ".nii.gz" if (upload.filename or "").endswith(".nii.gz") else ".nii"
    path = Path(directory) / f"{name}{suffix}"
    total = 0
    with path.open("wb") as output:
        while block := upload.file.read(1024 * 1024):
            total += len(block)
            if total > 128 * 1024 * 1024:
                raise HTTPException(413, "NIfTI file exceeds the upload limit.")
            output.write(block)
    return path


@app.post("/api/v1/classifications", dependencies=[Depends(require_worker)])
def classify(
    T1CE: Annotated[UploadFile, File(description="Three-dimensional contrast-enhanced T1 NIfTI")],
    mask: Annotated[UploadFile | None, File(description="Optional predicted tumor mask on the T1CE grid")] = None,
) -> Classification:
    with TemporaryDirectory(prefix="brained-classifier-") as directory:
        path = save_upload(T1CE, directory, "input")
        model, checksum = load_model()
        try:
            image = nib.load(path, mmap=False)
            if len(image.shape) != 3 or min(image.shape) < 2:
                raise ValueError("Expected a three-dimensional volume")
            canonical = nib.as_closest_canonical(image)
            if not np.isfinite(canonical.affine).all():
                raise ValueError("Invalid affine")
            plane = np.asarray(canonical.dataobj[:, :, canonical.shape[2] // 2]).T[::-1, :]
            selected = []
            if mask is not None:
                mask_image = nib.load(save_upload(mask, directory, "mask"), mmap=False)
                if mask_image.shape != image.shape or not np.allclose(mask_image.affine, image.affine, rtol=0, atol=1e-4):
                    raise ValueError("Mask and T1CE must share the same grid")
                labels = np.asarray(nib.as_closest_canonical(mask_image).dataobj)
                if not np.isin(labels, [0, 1, 2, 3]).all():
                    raise ValueError("Unexpected tumor labels")
                selected = axial_planes(np.asarray(canonical.dataobj), labels != 0)[:TOP_K]
            if selected:
                tumor_type, score = classify_prepared(model, [crop_masked_slice(i, m, CROP_MARGIN) for i, m in selected])
                version, preprocessing = MASK_VERSION, MASK_PREPROCESSING
            else:
                tumor_type, score = model.score(plane)
                version, preprocessing = VERSION, PREPROCESSING
        except (OSError, nib.filebasedimages.ImageFileError, ValueError) as error:
            raise HTTPException(422, "Expected valid T1CE and optional aligned tumor mask NIfTI.") from error
    return Classification(tumor_type=tumor_type, score=score, model=NAME, version=version,
                          preprocessing_version=preprocessing, weights_sha256=checksum)
