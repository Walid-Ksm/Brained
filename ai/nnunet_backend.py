"""Load the checksummed notebook export and predict on the supplied MRI grid."""

from hashlib import file_digest
import json
import logging
import os
from pathlib import Path, PurePosixPath
import re
import shutil
from tempfile import TemporaryDirectory
from threading import Lock
from time import perf_counter
from zipfile import ZipFile

import nibabel as nib
import numpy as np
import torch

from .brats import MODALITY_NAMES, TUMOR_LABELS
from .geometry import require_same_grid, validate_sequences
from .measures.affine import canonical_geometry
from .segmentation import GeometryError, measure_region_distances, save_mask

VERSION = "2.6.4"
PREPROCESSING = "nnunet-plans-native-nifti-v1"
LOGGER = logging.getLogger(__name__)


def unpack(archive, expected, config, destination):
    if not re.fullmatch(r"[a-fA-F0-9]{64}", expected):
        raise ValueError("Set SEG_NNUNET_SHA256 to the notebook's SHA-256.")
    if config not in {"2d", "3d_fullres"}:
        raise ValueError("Select the matching notebook configuration: 2d or 3d_fullres.")
    checkpoint = "fold_0/checkpoint_final.pth"
    with archive.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != expected.lower():
            raise ValueError("nnU-Net ZIP SHA-256 does not match.")
        stream.seek(0)
        with ZipFile(stream) as exported:
            pattern = re.compile(rf"Dataset101_[^/]+/nnUNetTrainer_50epochs__nnUNetPlans__{config}/{checkpoint}")
            matches = [name for name in exported.namelist() if pattern.fullmatch(name)]
            if len(matches) != 1:
                raise ValueError("Expected one trained fold-0 checkpoint for the selected configuration.")
            prefix = str(PurePosixPath(matches[0]).parent.parent)
            for name in ("dataset.json", "plans.json", checkpoint):
                target = destination / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with exported.open(f"{prefix}/{name}") as source, target.open("wb") as output:
                    shutil.copyfileobj(source, output)
    metadata = json.loads((destination / "dataset.json").read_text(encoding="utf-8"))
    channels = {int(index): MODALITY_NAMES[value.lower()] for index, value in metadata["channel_names"].items()}
    expected_labels = {"background": 0, "edema": 1, "non-enhancing tumor": 2, "enhancing tumour": 3}
    if set(channels) != set(range(4)) or set(channels.values()) != set(MODALITY_NAMES.values()) or metadata["labels"] != expected_labels:
        raise ValueError("Unexpected Task01 channel or label definitions in the notebook export.")
    return [channels[index] for index in range(4)]


def make_predictor(directory, device="cpu"):
    from importlib.metadata import version
    if version("nnunetv2") != VERSION:
        raise ValueError(f"Install nnunetv2=={VERSION} for this backend.")
    from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor
    predictor = nnUNetPredictor(device=torch.device(device), perform_everything_on_device=False,
                                tile_step_size=0.5, allow_tqdm=False)
    predictor.initialize_from_trained_model_folder(str(directory), use_folds=(0,))
    return predictor


class NNUNetSegmenter:
    def __init__(self, archive, checksum, config, predictor_factory=make_predictor, device="cpu"):
        if device not in {"cpu", "cuda"}:
            raise ValueError("Device must be cpu or cuda.")
        self.archive, self.checksum, self.config = archive, checksum, config
        self.predictor_factory = predictor_factory
        self.device = device
        self.lock = Lock()
        self.predictor = None

    @classmethod
    def from_environment(cls):
        directory = Path("data/weights").resolve()
        archive = Path(os.getenv("SEG_NNUNET_ARCHIVE", str(directory / "nnunet.zip"))).resolve()
        if archive.parent != directory:
            raise ValueError("Place the nnU-Net export inside data/weights/.")
        return cls(archive, os.getenv("SEG_NNUNET_SHA256", ""), os.getenv("SEG_NNUNET_CONFIG", "3d_fullres"),
                   device=os.getenv("SEG_DEVICE", "cpu"))

    def _initialize(self, directory):
        self.channels = unpack(self.archive, self.checksum, self.config, directory)
        if self.device == "cuda":
            if not torch.cuda.is_available() or torch.cuda.mem_get_info()[0] < 2 * (1 << 30):
                LOGGER.warning("nnU-Net CUDA unavailable or below 2 GiB free; falling back to CPU.")
                self.device = "cpu"
        if self.predictor_factory is make_predictor:
            self.predictor = make_predictor(directory, self.device)
        else:
            self.predictor = self.predictor_factory(directory)

    def predict(self, sequences, output):
        reference = validate_sequences(sequences)
        try:
            canonical_geometry(reference.affine, reference.shape)
        except ValueError as error:
            raise GeometryError("INVALID_GEOMETRY", str(error)) from error
        with self.lock, TemporaryDirectory(prefix="brained-nnunet-") as scratch:
            directory = Path(scratch)
            start = perf_counter()
            if self.predictor is None:
                self._initialize(directory / "model")
            paths = []
            for index, channel in enumerate(self.channels):
                path = directory / f"case_{index:04}.nii.gz"
                nib.save(sequences[channel], path)
                paths.append(str(path))
            prefix = directory / "prediction"
            peak_memory = None
            if self.device == "cuda":
                torch.cuda.reset_peak_memory_stats()
            try:
                self.predictor.predict_from_files_sequential([paths], [str(prefix)])
            except torch.cuda.OutOfMemoryError:
                if self.device != "cuda":
                    raise
                LOGGER.warning("nnU-Net ran out of CUDA memory; falling back to CPU.")
                self.predictor = None
                self.device = "cpu"
                torch.cuda.empty_cache()
                self._initialize(directory / "model")
                self.predictor.predict_from_files_sequential([paths], [str(prefix)])
            finally:
                if self.device == "cuda":
                    peak_memory = torch.cuda.max_memory_allocated()
                    self.predictor.network.to("cpu")
                    torch.cuda.empty_cache()
            seconds = perf_counter() - start
            mask = nib.load(prefix.with_suffix(".nii.gz"))
            require_same_grid(reference, mask, "Mask")
            labels = np.asarray(mask.dataobj)
            if not np.isin(labels, [0, 1, 2, 3]).all():
                raise ValueError("nnU-Net output contains unknown Task01 labels.")
            save_mask(labels, reference, output)
            return {
                "model": "nnunetv2", "version": f"{VERSION}-{self.config}-{self.checksum.lower()[:12]}",
                "weights_sha256": self.checksum.lower(), "preprocessing_version": PREPROCESSING,
                "effective_device": self.device, "inference_seconds": seconds,
                "cuda_peak_allocated_bytes": peak_memory,
                "inference_config": {"configuration": self.config, "fold": 0, "tile_step_size": 0.5},
                "label_legend": {0: "background", **TUMOR_LABELS},
                "distances_mm": measure_region_distances(labels, sequences, reference.affine),
            }
