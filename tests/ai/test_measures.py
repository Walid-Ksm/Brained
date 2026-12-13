import numpy as np
import pytest
from scipy.spatial.distance import pdist

from ai.measures import max_diameter_mm, region_volumes_cm3, volume_cm3


def test_anisotropic_sphere_volume():
    spacing = np.array([0.8, 1.2, 2.0])
    radius = 25.0
    axis = [np.arange(-np.ceil(radius / step), np.ceil(radius / step) + 1) * step for step in spacing]
    x, y, z = np.meshgrid(*axis, indexing="ij", sparse=True)
    sphere = x**2 + y**2 + z**2 <= radius**2
    affine = np.diag([*spacing, 1.0])
    # The voxelized sphere approximates the analytic sphere within 2%.
    assert volume_cm3(sphere, affine) == pytest.approx(4 * np.pi * radius**3 / 3000, rel=0.02)


def test_axis_permutation_and_flip_preserve_volume_and_exact_diameter():
    mask = np.zeros((4, 5, 6), dtype=bool)
    mask[1:3, 1:4, 2:5] = True
    mask[3, 4, 0] = True
    affine = np.array([[1.2, 0.4, 0, 5], [0, 0.8, 0.2, 3], [0, 0, 2.0, 0], [0, 0, 0, 1]])
    transformed = mask.transpose(2, 0, 1)[::-1, :, :]
    old_indices = np.array([[0, 1, 0, 0], [0, 0, 1, 0], [-1, 0, 0, 5], [0, 0, 0, 1]])
    world = np.argwhere(mask) @ affine[:3, :3].T + affine[:3, 3]
    assert max_diameter_mm(mask, affine) == pytest.approx(pdist(world).max())
    assert max_diameter_mm(transformed, affine @ old_indices) == pytest.approx(max_diameter_mm(mask, affine))
    assert volume_cm3(transformed, affine @ old_indices) == pytest.approx(volume_cm3(mask, affine))


def test_empty_single_and_disconnected_masks():
    affine = np.diag([2.0, 1.0, 4.0, 1.0])
    mask = np.zeros((4, 3, 3), dtype=bool)
    assert volume_cm3(mask, affine) == 0
    assert max_diameter_mm(mask, affine) == 0
    mask[1, 1, 1] = True
    assert volume_cm3(mask, affine) == pytest.approx(0.008)
    assert max_diameter_mm(mask, affine) == 0
    mask[3, 2, 2] = True
    assert max_diameter_mm(mask, affine) == pytest.approx(np.sqrt(33))


def test_coplanar_hull_and_per_label_union():
    affine = np.eye(4)
    mask = np.zeros((3, 4, 2), dtype=int)
    mask[:, :, 1] = 9
    mask[0, 0, 1] = 1
    mask[2, 3, 1] = 2
    tumor = np.isin(mask, [1, 2, 3])
    assert max_diameter_mm(mask, affine) == pytest.approx(np.sqrt(13))
    total, volumes = region_volumes_cm3(mask, affine, [1, 2, 3])
    assert volumes == {1: 0.001, 2: 0.001, 3: 0.0}
    assert total == pytest.approx(volume_cm3(tumor, affine))


@pytest.mark.parametrize("affine", [None, np.eye(3), np.zeros((4, 4)), np.eye(4) * np.nan])
def test_invalid_affine_rejected_even_on_empty_mask(affine):
    mask = np.zeros((2, 2, 2), dtype=bool)
    for measure in (volume_cm3, max_diameter_mm):
        with pytest.raises(ValueError, match="affine"):
            measure(mask, affine)
    with pytest.raises(ValueError, match="affine"):
        region_volumes_cm3(mask, affine, [1, 2, 3])
