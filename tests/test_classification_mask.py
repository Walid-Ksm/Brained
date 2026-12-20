import importlib.util
from pathlib import Path

import nibabel as nib
import numpy as np
import torch
from fastapi.testclient import TestClient


def test_optional_classification_mask_and_fallback(monkeypatch):
    directory = Path("ai/classification-service").resolve()
    monkeypatch.syspath_prepend(str(directory))
    spec = importlib.util.spec_from_file_location("classification_mask_app", directory / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    class Stub:
        def score(self, image):
            return "meningioma", 1.0

        def __call__(self, batch):
            assert tuple(batch.shape[1:]) == (1, 64, 64)
            return torch.tensor([[0.0, 2.0, 1.0]]).repeat(len(batch), 1)

    monkeypatch.setattr(module, "load_model", lambda: (Stub(), "checksum"))
    module.app.dependency_overrides[module.require_worker] = lambda: None
    image = nib.Nifti1Image(np.arange(64, dtype=np.float32).reshape((4, 4, 4)), np.eye(4))
    labels = np.zeros((4, 4, 4), dtype=np.uint8)
    labels[1:3, 1:3, 3] = 1
    with TestClient(module.app) as client:
        def classify(mask=None):
            files = {"T1CE": ("image.nii", image.to_bytes())}
            if mask is not None:
                files["mask"] = ("mask.nii", mask.to_bytes())
            return client.post("/api/v1/classifications", files=files)

        masked = classify(nib.Nifti1Image(labels, np.eye(4)))
        assert masked.status_code == 200
        assert masked.json()["tumor_type"] == "glioma"
        assert "mask" in masked.json()["version"]
        assert classify(nib.Nifti1Image(np.zeros_like(labels), np.eye(4))).json()["tumor_type"] == "meningioma"
        assert classify().json()["tumor_type"] == "meningioma"
        shifted = np.eye(4)
        shifted[0, 3] = 2
        assert classify(nib.Nifti1Image(labels, shifted)).status_code == 422
