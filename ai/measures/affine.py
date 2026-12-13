import numpy as np
from nibabel.orientations import inv_ornt_aff, io_orientation


def validate_affine(affine) -> np.ndarray:
    """Return a finite, invertible 4×4 voxel-to-world affine."""
    try:
        matrix = np.asarray(affine, dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError("Expected a finite 4×4 spatial affine.") from exc
    if matrix.shape != (4, 4) or not np.isfinite(matrix).all():
        raise ValueError("Expected a finite 4×4 spatial affine.")
    if not np.allclose(matrix[3], [0, 0, 0, 1], rtol=0, atol=1e-8):
        raise ValueError("A spatial affine must end with [0, 0, 0, 1].")
    voxel_volume = abs(np.linalg.det(matrix[:3, :3]))
    if not np.isfinite(voxel_volume) or voxel_volume <= 0:
        raise ValueError("The spatial affine must be invertible and have finite voxel volume.")
    return matrix


def canonical_geometry(affine, shape):
    """Return the orientation and spacing of an axis-aligned grid in RAS order."""
    matrix = validate_affine(affine)
    orientation = io_orientation(matrix)
    canonical_affine = matrix @ inv_ornt_aff(orientation, shape)
    axes = canonical_affine[:3, :3]
    spacing = np.linalg.norm(axes, axis=0)
    if not np.allclose(axes / spacing, np.eye(3), rtol=0, atol=1e-6):
        raise ValueError("Distance requires an axis-aligned grid after reorientation. Oblique or sheared affine supplied.")
    return orientation, spacing
