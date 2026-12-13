import numpy as np
import pytest

from ai.measures import STRUCTURE_MASKS, distance_to_structure_mm, nearest_structure_points


def test_cube_distance_and_nearest_voxels():
    tumor = np.zeros((8, 5, 5), dtype=bool)
    other = np.zeros_like(tumor)
    tumor[1:3, 1:3, 1:3] = True
    other[5:7, 1:3, 1:3] = True
    nearest = nearest_structure_points(tumor, other, np.eye(4))
    assert nearest.distance_mm == 3.0
    assert tumor[nearest.tumor_voxel]
    assert other[nearest.structure_voxel]
    assert np.linalg.norm(np.subtract(nearest.tumor_voxel, nearest.structure_voxel)) == 3.0


def test_anisotropic_spacing_and_orientation_invariance():
    tumor = np.zeros((8, 8, 5), dtype=bool)
    other = np.zeros_like(tumor)
    tumor[1:3, 1:3, 1:3] = True
    other[5:7, 4:6, 1:3] = True
    affine = np.diag([2.0, 3.0, 4.0, 1.0])
    canonical = nearest_structure_points(tumor, other, affine)
    assert canonical.distance_mm == pytest.approx(np.hypot(3 * 2, 2 * 3))

    old_indices = np.array([[0, 1, 0, 0], [0, 0, 1, 0], [-1, 0, 0, 4], [0, 0, 0, 1]])
    reoriented = nearest_structure_points(
        tumor.transpose(2, 0, 1)[::-1],
        other.transpose(2, 0, 1)[::-1],
        affine @ old_indices,
    )
    assert reoriented == canonical


def test_brain_surface_registry_fills_holes_and_uses_all_sequences():
    first = np.zeros((7, 7, 7))
    first[1:6, 1:6, 1:6] = 1
    first[3, 3, 3] = 0
    first[1, 1, 1] = 0
    second = np.zeros_like(first)
    second[1, 1, 1] = -2
    expected = np.zeros(first.shape, dtype=bool)
    expected[1:6, 1:6, 1:6] = True
    expected[2:5, 2:5, 2:5] = False

    assert set(STRUCTURE_MASKS) == {"brain_surface"}
    surface = STRUCTURE_MASKS["brain_surface"]([first, second])
    np.testing.assert_array_equal(surface, expected)


def test_tumor_touching_brain_surface_has_zero_distance():
    sequence = np.zeros((7, 7, 7))
    sequence[1:6, 1:6, 1:6] = 1
    surface = STRUCTURE_MASKS["brain_surface"]([sequence])
    tumor = np.zeros_like(surface)
    tumor[1:3, 3, 3] = True
    nearest = nearest_structure_points(tumor, surface, np.eye(4))
    assert nearest.distance_mm == 0
    assert nearest.tumor_voxel == nearest.structure_voxel == (1, 3, 3)


def test_empty_tumor_returns_no_distance():
    empty = np.zeros((3, 3, 3), dtype=bool)
    structure = ~empty
    assert distance_to_structure_mm(empty, structure, np.eye(4)) is None
    assert distance_to_structure_mm(structure, empty, np.eye(4)) is None


def test_rejects_different_shapes_and_oblique_affine():
    mask = np.ones((3, 3, 3), dtype=bool)
    with pytest.raises(ValueError, match="same grid shape"):
        distance_to_structure_mm(mask, mask[:2], np.eye(4))
    angle = np.pi / 12
    affine = np.eye(4)
    affine[:2, :2] = [[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]]
    with pytest.raises(ValueError, match="Oblique"):
        distance_to_structure_mm(mask, mask, affine)
