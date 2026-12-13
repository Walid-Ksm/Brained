import numpy as np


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
