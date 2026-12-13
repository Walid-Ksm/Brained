from collections.abc import Callable, Iterable

import numpy as np
from scipy.ndimage import binary_erosion, binary_fill_holes

from .measurements import _mask_array


def brain_surface(sequences: Iterable[np.ndarray]) -> np.ndarray:
    """Return the inner six-connected boundary on the supplied sequence grid.

    Assumes skull-stripped, co-registered input. The brain mask is the union
    of nonzero voxels across sequences with enclosed 3D holes filled.
    """
    arrays = iter(sequences)
    first = next(arrays, None)
    if first is None:
        raise ValueError("Brain surface requires at least one input sequence.")
    brain = _mask_array(first) != 0
    for sequence in arrays:
        array = _mask_array(sequence)
        if array.shape != brain.shape:
            raise ValueError("Input sequences must have the same grid shape.")
        brain |= array != 0

    filled = binary_fill_holes(brain)
    return filled & ~binary_erosion(filled)


STRUCTURE_MASKS: dict[str, Callable[[Iterable[np.ndarray]], np.ndarray]] = {
    "brain_surface": brain_surface,
}
