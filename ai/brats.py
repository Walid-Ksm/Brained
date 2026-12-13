"""Task01 channel and label conventions for the MONAI BraTS bundle."""

import numpy as np

MODALITY_NAMES = {"flair": "FLAIR", "t1w": "T1", "t1gd": "T1CE", "t2w": "T2"}
BUNDLE_INPUTS = ("T1CE", "T1", "T2", "FLAIR")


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
