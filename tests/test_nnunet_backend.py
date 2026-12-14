import hashlib
import json
from zipfile import ZipFile

import nibabel as nib
import numpy as np
import pytest

from ai.nnunet_backend import NNUNetSegmenter


def test_verified_archive_and_mask_on_original_grid(tmp_path):
    archive = tmp_path / "weights.zip"
    prefix = "Dataset101_BrainTumour/nnUNetTrainer_50epochs__nnUNetPlans__2d"
    with ZipFile(archive, "w") as output:
        output.writestr(prefix + "/dataset.json", json.dumps({
            "channel_names": dict(enumerate(["FLAIR", "T1w", "t1gd", "T2w"])),
            "labels": {"background": 0, "edema": 1, "non-enhancing tumor": 2, "enhancing tumour": 3},
        }))
        output.writestr(prefix + "/plans.json", "{}")
        output.writestr(prefix + "/fold_0/checkpoint_final.pth", "stub")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    image = nib.Nifti1Image(np.ones((8, 8, 8), dtype=np.uint8), np.eye(4))
    image.header.set_xyzt_units("mm")
    sequences = {name: image for name in ("T1", "T1CE", "T2", "FLAIR")}

    class Stub:
        def predict_from_files_sequential(self, inputs, outputs):
            assert len(inputs[0]) == 4
            nib.save(nib.load(inputs[0][0]), outputs[0] + ".nii.gz")

    output = tmp_path / "mask.nii.gz"
    with pytest.raises(ValueError, match="does not match"):
        NNUNetSegmenter(archive, "0" * 64, "2d", lambda _: Stub()).predict(sequences, output)
    result = NNUNetSegmenter(archive, digest, "2d", lambda _: Stub()).predict(sequences, output)
    assert result["weights_sha256"] == digest
    assert np.array_equal(nib.load(output).affine, image.affine)
