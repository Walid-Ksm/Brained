import nibabel as nib
import numpy as np
import pytest

from ai.geometry import SEQUENCES, GeometryError, validate_mask, validate_sequences
from ai.inspect_task01 import load_sequences


def _image(shape=(3, 4, 5), *, affine=None, units="mm", signal=0.0):
    image = nib.Nifti1Image(np.full(shape, signal), np.eye(4) if affine is None else affine)
    image.header.set_xyzt_units(units)
    return image


def _sequences():
    return {name: _image() for name in SEQUENCES}


def test_loaded_channels_follow_metadata():
    image = _image((3, 4, 5, 4))
    image.dataobj[...] = np.arange(4)
    metadata = {"modality": {"0": "t1gd", "1": "T2w", "2": "T1w", "3": "FLAIR"}}
    _, sequences = load_sequences(image, metadata)
    assert np.all(sequences["T1CE"].dataobj == 0)
    assert np.all(sequences["FLAIR"].dataobj == 3)
    assert validate_sequences(sequences).shape == (3, 4, 5)


def test_missing_sequence():
    sequences = _sequences()
    del sequences["FLAIR"]
    with pytest.raises(GeometryError, match="FLAIR") as error:
        validate_sequences(sequences)
    assert error.value.code == "MISSING_SEQUENCE"


@pytest.mark.parametrize("displacement", [0.00001, 0.01])
def test_affine_tolerance_and_matching_shape(displacement):
    affine = np.eye(4)
    affine[1, 3] = displacement
    sequences = _sequences()
    sequences["T2"] = _image(affine=affine)
    if displacement < 1e-4:
        validate_sequences(sequences)
    else:
        with pytest.raises(GeometryError, match="affine") as error:
            validate_sequences(sequences)
        assert error.value.code == "GEOMETRY_MISMATCH"


@pytest.mark.parametrize("case", ["unit", "nonfinite", "dimension", "spacing"])
def test_invalid_sequences(case):
    sequences = _sequences()
    if case == "unit":
        sequences["T1"] = _image(units="unknown")
    elif case == "nonfinite":
        sequences["T1"] = _image(signal=np.nan)
    elif case == "dimension":
        sequences["T1"] = _image((2, 2, 2, 1))
    else:
        sequences["T1"].header["pixdim"][1] = np.nan
    with pytest.raises(GeometryError) as error:
        validate_sequences(sequences)
    assert error.value.code == "INVALID_GEOMETRY"


def test_mask_must_match_reference_grid():
    reference = validate_sequences(_sequences())
    validate_mask(_image(), reference)
    for mask in [_image((4, 3, 5)), _image(affine=np.diag([2.0, 1, 1, 1]))]:
        with pytest.raises(GeometryError) as error:
            validate_mask(mask, reference)
        assert error.value.code == "GEOMETRY_MISMATCH"
