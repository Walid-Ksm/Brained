"""Run the pinned MONAI bundle and save a mask on the original MRI grid."""

import argparse
from contextlib import nullcontext
from dataclasses import asdict, dataclass
from hashlib import file_digest
import json
import logging
from pathlib import Path
from threading import Lock
from time import perf_counter

import nibabel as nib
import numpy as np
import psutil
import torch
from monai.inferers import sliding_window_inference
from monai.networks.nets import SegResNet
from monai.transforms import NormalizeIntensity

from .brats import REGION_LABELS, TUMOR_LABELS, bundle_regions_to_labels, load_sequences, stack_bundle_inputs
from .geometry import GeometryError, validate_mask, validate_sequences
from .measures import STRUCTURE_MASKS, region_distances_mm
from .measures.affine import canonical_geometry

BUNDLE_ROOT = Path("data/models/brats_mri_segmentation")
MODEL = "brats_mri_segmentation"
VERSION = "0.5.4"
WEIGHTS_SHA256 = "860ccb3f1c21c99d0410ad8a1ac4ef6b8fab60cec0a503b0ba42675741a750ae"
PREPROCESSING_VERSION = "msd-monai-nonzero-v1"
DEFAULT_ROI = (96, 96, 96)
OVERLAP = 0.5
LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class InferenceConfig:
    device: str = "cpu"
    roi: tuple[int, int, int] = DEFAULT_ROI

    def __post_init__(self):
        if self.device not in {"cpu", "cuda"}:
            raise ValueError("Device must be cpu or cuda.")
        if len(self.roi) != 3 or any(value < 16 or value % 8 for value in self.roi):
            raise ValueError("ROI must have three dimensions divisible by 8, each at least 16.")


def _gpu_requirement(roi):
    # Conservative headroom for the model, CUDA workspace and feature maps.
    return (1 << 30) + 1024 * int(np.prod(roi))


def _select_device(config):
    if config.device == "cpu":
        return "cpu", None, None
    if not torch.cuda.is_available():
        return "cpu", None, "CUDA is unavailable in this PyTorch runtime."
    try:
        free, _ = torch.cuda.mem_get_info()
    except RuntimeError:
        return "cpu", None, "CUDA could not report free memory."
    required = _gpu_requirement(config.roi)
    if free < required:
        return "cpu", free, f"CUDA has {free // (1 << 20)} MiB free, below the {required // (1 << 20)} MiB estimate."
    return "cuda", free, None


def save_mask(labels, reference, output: Path):
    header = reference.header.copy()
    header.set_data_dtype(np.uint8)
    mask = type(reference)(labels, reference.affine, header)
    validate_mask(mask, reference)
    output.parent.mkdir(parents=True, exist_ok=True)
    nib.save(mask, output)


def _peak_process_memory():
    info = psutil.Process().memory_info()
    if hasattr(info, "peak_wset"):
        return info.peak_wset
    import resource
    import sys

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def measure_region_distances(labels, sequences, affine):
    structure = "brain_surface"
    surface = STRUCTURE_MASKS[structure](image.dataobj for image in sequences.values())
    regions = {name: np.isin(labels, ids) for name, ids in REGION_LABELS.items()}
    distances = region_distances_mm(regions, surface, affine)
    return [
        {"structure": structure, "region": region, "distance_mm": distance}
        for region, distance in distances.items()
    ]


class Segmenter:
    def __init__(self, config: InferenceConfig, bundle_root: Path = BUNDLE_ROOT):
        self.config = config
        self.bundle_root = bundle_root
        self._models = {}
        self._lock = Lock()

    def _load_model(self, device):
        if device not in self._models:
            checkpoint = self.bundle_root / "models/model.pt"
            with checkpoint.open("rb") as source:
                if file_digest(source, "sha256").hexdigest() != WEIGHTS_SHA256:
                    raise ValueError("Checkpoint SHA-256 does not match the pinned MONAI release.")
            settings = json.loads((self.bundle_root / "configs/inference.json").read_text(encoding="utf-8"))
            definition = settings["network_def"].copy()
            if definition.pop("_target_") != "SegResNet":
                raise ValueError("Unexpected network definition in the MONAI bundle.")
            model = SegResNet(**definition)
            model.load_state_dict(torch.load(checkpoint, map_location="cpu", weights_only=True))
            self._models[device] = model.eval().to(device)
        return self._models[device]

    def _infer(self, image, device):
        if device == "cuda":
            torch.cuda.reset_peak_memory_stats()
        start = perf_counter()
        network = self._load_model(device)
        autocast = torch.autocast("cuda") if device == "cuda" else nullcontext()
        with torch.inference_mode(), autocast:
            logits = sliding_window_inference(
                image, self.config.roi, 1, network, overlap=OVERLAP, sw_device=device, device="cpu"
            )
        if device == "cuda":
            torch.cuda.synchronize()
        seconds = perf_counter() - start
        if not torch.isfinite(logits).all().item():
            raise RuntimeError("Segmentation returned non-finite logits.")
        gpu_peak = torch.cuda.max_memory_allocated() if device == "cuda" else None
        return bundle_regions_to_labels((logits[0] >= 0).numpy()), seconds, gpu_peak

    def predict(self, sequences, output: Path) -> dict:
        reference = validate_sequences(sequences)
        if not np.allclose(np.linalg.norm(reference.affine[:3, :3], axis=0), 1, rtol=0, atol=1e-3):
            raise GeometryError("INVALID_GEOMETRY", "MONAI BraTS requires 1 mm isotropic input.")
        try:
            canonical_geometry(reference.affine, reference.shape)
        except ValueError as error:
            raise GeometryError("INVALID_GEOMETRY", str(error)) from error

        with self._lock:
            image = NormalizeIntensity(nonzero=True, channel_wise=True)(
                torch.from_numpy(stack_bundle_inputs(sequences))
            ).as_subclass(torch.Tensor).unsqueeze(0)
            device, free, fallback = _select_device(self.config)
            if fallback:
                LOGGER.warning("%s Falling back to CPU inference.", fallback)
            retry_cpu = False
            try:
                labels, seconds, peak_gpu = self._infer(image, device)
            except torch.cuda.OutOfMemoryError:
                if device == "cpu":
                    raise
                retry_cpu = True
            if retry_cpu:
                self._models.pop("cuda", None)
                torch.cuda.empty_cache()
                fallback = "CUDA exhausted memory during inference."
                LOGGER.warning("%s Falling back to CPU inference.", fallback)
                device = "cpu"
                labels, seconds, peak_gpu = self._infer(image, device)
            distances = measure_region_distances(labels, sequences, reference.affine)
            save_mask(labels, reference, output)
            return {
                "model": MODEL,
                "version": VERSION,
                "weights_sha256": WEIGHTS_SHA256,
                "preprocessing_version": PREPROCESSING_VERSION,
                "label_legend": {0: "background", **TUMOR_LABELS},
                "inference_config": {**asdict(self.config), "overlap": OVERLAP, "window_batch_size": 1},
                "effective_device": device,
                "fallback_reason": fallback,
                "cuda_free_bytes_before_load": free,
                "cuda_peak_allocated_bytes": peak_gpu,
                "process_peak_rss_bytes": _peak_process_memory(),
                "inference_seconds": seconds,
                "torch_version": str(torch.__version__),
                "torch_cpu_threads": torch.get_num_threads(),
                "distances_mm": distances,
            }


def load_msd_case(dataset: Path, case: str, metadata):
    if not case.startswith("BRATS_") or not case.removeprefix("BRATS_").isdigit():
        raise ValueError("Expected an MSD case ID of the form BRATS_###.")
    image = nib.load(dataset / "imagesTr" / f"{case}.nii.gz")
    return load_sequences(image, metadata)[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("data/Task01_BrainTumour"))
    parser.add_argument("--case", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--roi", type=int, nargs=3, default=DEFAULT_ROI)
    parser.add_argument("--cpu-threads", type=int, default=4)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    torch.set_num_threads(args.cpu_threads)
    metadata = json.loads((args.dataset / "dataset.json").read_text(encoding="utf-8"))
    segmenter = Segmenter(InferenceConfig(args.device, tuple(args.roi)))
    record = segmenter.predict(load_msd_case(args.dataset, args.case, metadata), args.output)
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
