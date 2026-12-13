from dataclasses import dataclass

import numpy as np
from nibabel.orientations import apply_orientation, inv_ornt_aff, io_orientation
from scipy.ndimage import distance_transform_edt

from .affine import validate_affine
from .measurements import _mask_array


@dataclass(frozen=True)
class NearestPoints:
    """Distance and nearest voxel centers in canonical RAS voxel indices."""

    distance_mm: float
    tumor_voxel: tuple[int, int, int]
    structure_voxel: tuple[int, int, int]


def nearest_structure_points(tumor_mask, structure_mask, affine) -> NearestPoints | None:
    """Find the nearest tumor and structure voxel centers on a shared grid.

    The affine maps into millimetres. Empty masks give no distance. After
    reorientation to RAS, oblique and sheared grids are rejected because
    spacing alone cannot describe distances on those grids under this contract.
    """
    matrix = validate_affine(affine)
    tumor = _mask_array(tumor_mask).astype(bool, copy=False)
    structure = _mask_array(structure_mask).astype(bool, copy=False)
    if tumor.shape != structure.shape:
        raise ValueError("Tumor and structure masks must have the same grid shape.")

    orientation = io_orientation(matrix)
    canonical_affine = matrix @ inv_ornt_aff(orientation, tumor.shape)
    axes = canonical_affine[:3, :3]
    spacing = np.linalg.norm(axes, axis=0)
    if not np.allclose(axes / spacing, np.eye(3), rtol=0, atol=1e-6):
        raise ValueError("Distance requires an axis-aligned grid after reorientation. Oblique or sheared affine supplied.")

    tumor = apply_orientation(tumor, orientation)
    structure = apply_orientation(structure, orientation)
    if not tumor.any() or not structure.any():
        return None

    distances, indices = distance_transform_edt(~structure, sampling=spacing, return_indices=True)
    foreground_index = np.flatnonzero(tumor)[np.argmin(distances[tumor])]
    tumor_voxel = tuple(map(int, np.unravel_index(foreground_index, tumor.shape)))
    structure_voxel = tuple(map(int, indices[(slice(None), *tumor_voxel)]))
    return NearestPoints(float(distances[tumor_voxel]), tumor_voxel, structure_voxel)


def distance_to_structure_mm(tumor_mask, structure_mask, affine) -> float | None:
    """Return the minimum physical distance in millimetres or None for an empty mask."""
    nearest = nearest_structure_points(tumor_mask, structure_mask, affine)
    return None if nearest is None else nearest.distance_mm
