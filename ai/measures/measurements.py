from collections.abc import Iterable

import numpy as np
from scipy.spatial import ConvexHull, distance

from .affine import validate_affine


def _mask_array(mask) -> np.ndarray:
    array = np.asarray(mask)
    if array.ndim != 3:
        raise ValueError("Expected a 3D mask.")
    if not np.isfinite(array).all():
        raise ValueError("The mask must contain finite values.")
    return array


def volume_cm3(mask, affine) -> float:
    """Measure the volume of the nonzero voxels. An empty mask gives 0.0."""
    matrix = validate_affine(affine)
    return float(np.count_nonzero(_mask_array(mask)) * abs(np.linalg.det(matrix[:3, :3])) / 1000)


def region_volumes_cm3(mask, affine, tumor_labels: Iterable[int]) -> tuple[float, dict[int, float]]:
    """Return the union volume and the volume of each supplied tumor label."""
    matrix = validate_affine(affine)
    array = _mask_array(mask)
    voxel_volume = abs(np.linalg.det(matrix[:3, :3])) / 1000
    volumes = {label: float(np.count_nonzero(array == label) * voxel_volume) for label in tumor_labels}
    return sum(volumes.values(), 0.0), volumes


def max_diameter_mm(mask, affine) -> float:
    """Measure the largest 3D distance between foreground voxel centers.

    The result is 0.0 with fewer than two voxels. Disconnected regions are
    considered together. This is distinct from the RANO axial bidimensional measure.
    """
    matrix = validate_affine(affine)
    voxels = np.argwhere(_mask_array(mask))
    if len(voxels) < 2:
        return 0.0

    # The affine preserves convex hull vertices and affine rank.
    # Centering also makes the diameter independent of large world translations.
    coordinates = voxels - voxels[0]
    _, singular_values, axes = np.linalg.svd(coordinates, full_matrices=False)
    tolerance = singular_values[0] * max(coordinates.shape) * np.finfo(float).eps
    rank = np.count_nonzero(singular_values > tolerance)
    if rank == 1:
        projection = coordinates @ axes[0]
        vertices = coordinates[[projection.argmin(), projection.argmax()]]
    else:
        projected = coordinates @ axes[:rank].T if rank == 2 else coordinates
        vertices = coordinates[ConvexHull(projected).vertices]

    world = vertices @ matrix[:3, :3].T
    return float(distance.pdist(world).max())
