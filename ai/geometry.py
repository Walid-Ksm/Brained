from collections.abc import Mapping

import nibabel as nib
import numpy as np

from .measures.affine import validate_affine

NiftiImage = nib.Nifti1Image | nib.Nifti2Image
SEQUENCES = ("T1", "T1CE", "T2", "FLAIR")
AFFINE_ATOL = 1e-4


class GeometryError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def validate_volume(image: NiftiImage, name: str) -> None:
    if not isinstance(image, (nib.Nifti1Image, nib.Nifti2Image)):
        raise GeometryError("UNSUPPORTED_FORMAT", f"{name}: expected a single-file NIfTI image.")
    if len(image.shape) != 3 or min(image.shape) < 1:
        raise GeometryError("INVALID_GEOMETRY", f"{name}: expected a nonempty 3D volume.")
    if image.header.get_xyzt_units()[0] != "mm":
        raise GeometryError("INVALID_GEOMETRY", f"{name}: expected millimetre spatial units.")
    spacing = np.asarray(image.header.get_zooms())
    if not np.isfinite(spacing).all() or np.any(spacing <= 0):
        raise GeometryError("INVALID_GEOMETRY", f"{name}: expected positive finite voxel spacing.")
    try:
        validate_affine(image.affine)
    except ValueError as exc:
        raise GeometryError("INVALID_GEOMETRY", f"{name}: {exc}") from exc
    if not np.isfinite(np.asanyarray(image.dataobj)).all():
        raise GeometryError("INVALID_GEOMETRY", f"{name}: voxels must be finite.")


def require_same_grid(reference: NiftiImage, image: NiftiImage, name: str) -> None:
    if image.shape != reference.shape or not np.allclose(
        image.affine, reference.affine, rtol=0, atol=AFFINE_ATOL
    ):
        raise GeometryError("GEOMETRY_MISMATCH", f"{name}: shape and affine must match the reference grid.")


def validate_sequences(sequences: Mapping[str, NiftiImage]) -> NiftiImage:
    missing = [name for name in SEQUENCES if name not in sequences]
    if missing:
        raise GeometryError("MISSING_SEQUENCE", f"Missing sequences: {', '.join(missing)}.")
    unexpected = sorted(sequences.keys() - set(SEQUENCES))
    if unexpected:
        raise GeometryError("INVALID_GEOMETRY", f"Unexpected sequences: {', '.join(unexpected)}.")

    reference = sequences["T1"]
    for name in SEQUENCES:
        image = sequences[name]
        validate_volume(image, name)
        if name != "T1":
            require_same_grid(reference, image, name)
    return reference


def validate_mask(mask: NiftiImage, reference: NiftiImage) -> None:
    validate_volume(mask, "Mask")
    require_same_grid(reference, mask, "Mask")
