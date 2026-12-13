import numpy as np
from scipy.ndimage import binary_erosion
from scipy.spatial import cKDTree

from ai.measures.affine import validate_affine


def evaluate_region(prediction, reference, affine):
    matrix = validate_affine(affine)
    if prediction.ndim != 3 or prediction.shape != reference.shape:
        raise ValueError("Metrics require two 3D masks on the same grid.")
    pred_count = int(np.count_nonzero(prediction))
    ref_count = int(np.count_nonzero(reference))
    total = pred_count + ref_count
    dice = 2 * int(np.count_nonzero(prediction & reference)) / total if total else 1.0
    volume_error = abs(pred_count - ref_count) / ref_count if ref_count else None
    hd95 = None
    if pred_count and ref_count:
        pred_surface = np.argwhere(prediction & ~binary_erosion(prediction)) @ matrix[:3, :3].T
        ref_surface = np.argwhere(reference & ~binary_erosion(reference)) @ matrix[:3, :3].T
        forward = cKDTree(ref_surface).query(pred_surface)[0]
        backward = cKDTree(pred_surface).query(ref_surface)[0]
        hd95 = float(max(np.percentile(forward, 95), np.percentile(backward, 95)))
    return {
        "dice": dice, "hd95_mm": hd95, "relative_volume_error": volume_error,
        "prediction_voxels": pred_count, "reference_voxels": ref_count,
    }
