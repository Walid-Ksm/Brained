"""Shared preprocessing and CNN for the Cheng T1CE slice classifier."""

import numpy as np
import torch
from scipy.ndimage import zoom
from torch import nn

LABELS = ("meningioma", "glioma", "pituitary_tumor")
NAME = "cheng-t1ce-cnn"
VERSION = "1.0.0"
PREPROCESSING = "cheng-t1ce-minmax-64-v1"
SIZE = 64
MASK_PREPROCESSING = "cheng-t1ce-mask-topk-v2"
MASK_VERSION = "1.0.0-mask-v2"
TOP_K = 1
CROP_MARGIN = 1.0


def prepare_slice(image: np.ndarray) -> np.ndarray:
    image = np.asarray(image, dtype=np.float32)
    if image.ndim != 2 or min(image.shape) < 2 or not np.isfinite(image).all():
        raise ValueError("Expected a finite two-dimensional image")
    low, high = float(image.min()), float(image.max())
    if high <= low:
        raise ValueError("Image has no intensity variation")
    normalized = (image - low) / (high - low)
    return zoom(normalized, (SIZE / image.shape[0], SIZE / image.shape[1]), order=1)


def crop_masked_slice(image, mask, margin):
    """Crop the lesion bounding box plus a fractional margin per side."""
    image, mask = np.asarray(image), np.asarray(mask, dtype=bool)
    if image.shape != mask.shape or image.ndim != 2 or not mask.any():
        raise ValueError("Expected a nonempty tumor mask on the image grid")
    lower = np.argwhere(mask).min(axis=0)
    upper = np.argwhere(mask).max(axis=0) + 1
    padding = np.maximum(1, np.ceil((upper - lower) * margin).astype(int))
    lower = np.maximum(0, lower - padding)
    upper = np.minimum(image.shape, upper + padding)
    return prepare_slice(image[lower[0]:upper[0], lower[1]:upper[1]])


def axial_planes(image, mask):
    if image.shape != mask.shape or image.ndim != 3:
        raise ValueError("Expected matching 3D image and mask shapes")
    areas = np.count_nonzero(mask, axis=(0, 1))
    order = np.argsort(-areas.astype(np.int64), kind="stable")
    return [(np.asarray(image[:, :, index]).T[::-1, :],
             np.asarray(mask[:, :, index]).T[::-1, :]) for index in order if areas[index] > 0]


@torch.inference_mode()
def logits_for(model, prepared):
    batch = np.asarray(prepared, dtype=np.float32)
    return model(torch.from_numpy(batch[:, None])).numpy()


def classify_prepared(model, prepared):
    scores = logits_for(model, prepared).mean(axis=0)
    index = int(scores.argmax())
    return LABELS[index], float(scores[index])


class ChengClassifier(nn.Sequential):
    def __init__(self):
        super().__init__(
            nn.Conv2d(1, 16, 5, stride=2, padding=2), nn.BatchNorm2d(16), nn.ReLU(),
            nn.MaxPool2d(2),
            nn.Conv2d(16, 24, 3, padding=1), nn.BatchNorm2d(24), nn.ReLU(),
            nn.MaxPool2d(2),
            nn.Conv2d(24, 32, 3, padding=1), nn.BatchNorm2d(32), nn.ReLU(),
            nn.AdaptiveAvgPool2d(4), nn.Flatten(), nn.Dropout(0.2),
            nn.Linear(32 * 4 * 4, len(LABELS)),
        )

    @torch.inference_mode()
    def score(self, image: np.ndarray) -> tuple[str, float]:
        logits = self(torch.from_numpy(prepare_slice(image))[None, None])[0]
        index = int(logits.argmax())
        return LABELS[index], float(logits[index])
