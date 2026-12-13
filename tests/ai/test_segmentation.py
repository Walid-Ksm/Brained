from unittest.mock import patch

import nibabel as nib
import numpy as np
import pytest

from ai.geometry import GeometryError, SEQUENCES
from ai.segmentation import InferenceConfig, Segmenter, _select_device, measure_region_distances, save_mask


def test_geometry_fails_before_checkpoint_is_loaded(tmp_path):
    images = {name: nib.Nifti1Image(np.zeros((3, 4, 5), dtype=np.float32), np.eye(4)) for name in SEQUENCES}
    for image in images.values():
        image.header.set_xyzt_units("mm")
    images["FLAIR"].affine[0, 3] = 0.1
    model = Segmenter(InferenceConfig(), bundle_root=tmp_path / "missing")
    with pytest.raises(GeometryError, match="affine"):
        model.predict(images, tmp_path / "mask.nii.gz")


def test_saved_mask_preserves_reference_grid(tmp_path):
    affine = np.array([[-1, 0, 0, 8], [0, 1, 0, 2], [0, 0, 1, 1], [0, 0, 0, 1]])
    reference = nib.Nifti1Image(np.zeros((4, 6, 5), dtype=np.float32), affine)
    reference.header.set_xyzt_units("mm")
    labels = np.ones((4, 6, 5), dtype=np.uint8)
    path = tmp_path / "mask.nii.gz"
    save_mask(labels, reference, path)
    saved = nib.load(path)
    np.testing.assert_array_equal(saved.affine, reference.affine)
    np.testing.assert_array_equal(np.asarray(saved.dataobj), labels)
    assert saved.header.get_xyzt_units()[0] == "mm"
    assert saved.get_data_dtype() == np.uint8


def test_cuda_fallback_happens_before_loading_model():
    with (
        patch("ai.segmentation.torch.cuda.is_available", return_value=True),
        patch("ai.segmentation.torch.cuda.mem_get_info", return_value=(512 << 20, 4096 << 20)),
    ):
        device, free, message = _select_device(InferenceConfig("cuda"))
    assert device == "cpu"
    assert free == 512 << 20
    assert "below" in message


def test_invalid_roi_is_rejected():
    with pytest.raises(ValueError, match="divisible by 8"):
        InferenceConfig(roi=(95, 96, 96))


def test_three_nested_regions_have_distinct_distance_entries():
    affine = np.eye(4)
    brain = np.zeros((9, 9, 9), dtype=np.float32)
    brain[1:8, 1:8, 1:8] = 1
    labels = np.zeros_like(brain, dtype=np.uint8)
    labels[1, 4, 4] = 1
    labels[3, 4, 4] = 2
    result = measure_region_distances(labels, {"T1": nib.Nifti1Image(brain, affine)}, affine)
    assert result == [
        {"structure": "brain_surface", "region": "whole_tumor", "distance_mm": 0.0},
        {"structure": "brain_surface", "region": "tumor_core", "distance_mm": 2.0},
        {"structure": "brain_surface", "region": "enhancing_tumor", "distance_mm": None},
    ]
