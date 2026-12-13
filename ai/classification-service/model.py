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


def prepare_slice(image: np.ndarray) -> np.ndarray:
    image = np.asarray(image, dtype=np.float32)
    if image.ndim != 2 or min(image.shape) < 2 or not np.isfinite(image).all():
        raise ValueError("Expected a finite two-dimensional image")
    low, high = float(image.min()), float(image.max())
    if high <= low:
        raise ValueError("Image has no intensity variation")
    normalized = (image - low) / (high - low)
    return zoom(normalized, (SIZE / image.shape[0], SIZE / image.shape[1]), order=1)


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
