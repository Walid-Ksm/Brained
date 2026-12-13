import nibabel as nib
import numpy as np

from ai.brats import load_sequences, stack_bundle_inputs


def test_msd_channels_are_reordered_from_metadata():
    data = np.broadcast_to(np.arange(4, dtype=np.int16), (2, 3, 4, 4))
    image = nib.Nifti1Image(data, np.eye(4))
    metadata = {"modality": {"0": "FLAIR", "1": "T1w", "2": "t1gd", "3": "T2w"}}
    _, sequences = load_sequences(image, metadata)
    tensor = stack_bundle_inputs(sequences)
    assert tensor.dtype == np.float32
    assert tensor.shape == (4, 2, 3, 4)
    np.testing.assert_array_equal(tensor[:, 0, 0, 0], [2, 1, 3, 0])
