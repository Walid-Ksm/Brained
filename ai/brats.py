"""Task01 channel and label conventions for the MONAI BraTS bundle."""

import numpy as np

from .measures import region_distances_mm

MODALITY_NAMES = {"flair": "FLAIR", "t1w": "T1", "t1gd": "T1CE", "t2w": "T2"}
BUNDLE_INPUTS = ("T1CE", "T1", "T2", "FLAIR")
TUMOR_LABELS = {1: "edema", 2: "non_enhancing_tumor", 3: "enhancing_tumor"}
REGION_LABELS = {"whole_tumor": (1, 2, 3), "tumor_core": (2, 3), "enhancing_tumor": (3,)}


def load_sequences(image, metadata):
    channels = {int(index): MODALITY_NAMES[name.lower()] for index, name in metadata["modality"].items()}
    if image.ndim != 4 or set(channels) != set(range(image.shape[3])) or len(channels) != 4:
        raise ValueError("Expected one 4D Task01 image with exactly the four declared channels.")
    if set(channels.values()) != set(MODALITY_NAMES.values()):
        raise ValueError("Task01 metadata must declare each sequence exactly once.")
    return channels, {name: image.slicer[..., index] for index, name in channels.items()}


def stack_bundle_inputs(sequences):
    """Stack the named 3D sequences in the versioned bundle's input order."""
    return np.stack([np.asarray(sequences[name].dataobj, dtype=np.float32) for name in BUNDLE_INPUTS])


def bundle_regions_to_labels(regions: np.ndarray) -> np.ndarray:
    """Convert thresholded bundle channels (TC, WT, ET) into the MSD label map."""
    if regions.ndim != 4 or regions.shape[0] != 3 or regions.dtype != np.bool_:
        raise ValueError("Expected a boolean (3, X, Y, Z) mask in MONAI TC, WT, ET order.")
    core, whole, enhancing = regions
    labels = np.zeros(whole.shape, dtype=np.uint8)
    labels[whole] = 1
    labels[core] = 2
    labels[enhancing] = 3
    return labels


def brain_surface_distances(labels, surface, affine):
    regions = {name: np.isin(labels, ids) for name, ids in REGION_LABELS.items()}
    return [
        {"structure": "brain_surface", "region": region, "distance_mm": distance}
        for region, distance in region_distances_mm(regions, surface, affine).items()
    ]
