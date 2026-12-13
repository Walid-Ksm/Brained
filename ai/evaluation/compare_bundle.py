"""Run the released MONAI workflow and compare its output with service masks."""

import argparse
import csv
from hashlib import file_digest
import json
from pathlib import Path

import nibabel as nib
import numpy as np

from ai.brats import BUNDLE_INPUTS, REGION_LABELS
from ai.geometry import require_same_grid, validate_mask, validate_sequences
from ai.segmentation import BUNDLE_ROOT, WEIGHTS_SHA256, load_msd_case
from .metrics import evaluate_region
from .run import LIMITATION, write_csv

OFFICIAL_CONFIG_SHA256 = "22dead767f9bfcd6e3e7cbf5353ef1641e52f37acd9a20cc346361c1e603cf9e"


def lowest_whole_tumor_cases(per_case: Path, count: int = 3):
    with per_case.open(newline="", encoding="utf-8") as source:
        rows = [row for row in csv.DictReader(source) if row["region"] == "whole_tumor"]
    if len({row["case_id"] for row in rows}) != len(rows) or len(rows) < count:
        raise ValueError("Expected one whole-tumor result per evaluated case.")
    return [row["case_id"] for row in sorted(rows, key=lambda row: (float(row["dice"]), row["case_id"]))[:count]]


def official_labels(raw):
    if not np.isin(np.unique(raw), [0, 1, 2, 4]).all():
        raise ValueError("Official MONAI mask contains unexpected labels.")
    return np.array([0, 2, 1, 0, 3], dtype=np.uint8)[raw.astype(np.uint8)]


def verify_sha256(path, expected):
    with path.open("rb") as source:
        if file_digest(source, "sha256").hexdigest() != expected:
            raise ValueError(f"Official release checksum mismatch for {path.name}.")


def run_official(dataset, cases, workspace, mode, device):
    import torch
    from monai.bundle import run

    torch.set_num_threads(4)
    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("The official CUDA run requires CUDA-enabled PyTorch.")
    bundle = BUNDLE_ROOT.resolve()
    config = bundle / "configs/inference.json"
    verify_sha256(config, OFFICIAL_CONFIG_SHA256)
    verify_sha256(bundle / "models/model.pt", WEIGHTS_SHA256)
    metadata = json.loads((dataset / "dataset.json").read_text(encoding="utf-8"))
    workspace.mkdir(parents=True, exist_ok=True)
    entries = []
    for case in cases:
        sequences = load_msd_case(dataset, case, metadata)
        validate_sequences(sequences)
        paths = []
        for channel in BUNDLE_INPUTS:
            path = workspace / f"{case}_{channel}.nii.gz"
            nib.save(sequences[channel], path)
            paths.append(path.as_posix())
        entries.append({"image": paths})
    datalist = workspace / "datalist.json"
    datalist.write_text(json.dumps({"testing": entries}), encoding="utf-8")
    output = workspace / mode
    overrides = {
        "bundle_root": bundle.as_posix(),
        "data_list_file_path": datalist.as_posix(),
        "dataset_dir": workspace.as_posix(),
        "output_dir": output.as_posix(),
        "device": f"$torch.device('{device}')",
        "amp": device == "cuda",
        "dataloader#num_workers": 0,
        "dataloader#shuffle": False,
        "separate_folder": False,
    }
    if mode != "released":
        overrides["inferer#roi_size"] = [96, 96, 96]
    if mode == "service-like":
        overrides["inferer#device"] = "cpu"
    if mode in {"matched-roi-fixed-kernels", "service-like"}:
        overrides["initialize"] = [
            "$setattr(torch.backends.cudnn, 'benchmark', False)",
            "$@checkpointloader(@evaluator) if @load_pretrain else None",
        ]
    run(config_file=config.as_posix(), meta_file=(bundle / "configs/metadata.json").as_posix(), **overrides)
    return output


def compare_masks(dataset, predictions, official, cases, mode):
    rows = []
    for case in cases:
        reference = nib.load(dataset / "labelsTr" / f"{case}.nii.gz")
        service = nib.load(predictions / f"{case}.nii.gz")
        bundle = nib.load(official / f"{case}_T1CE_seg.nii.gz")
        validate_mask(service, reference)
        require_same_grid(reference, bundle, "Official bundle mask")
        actual = np.asarray(service.dataobj)
        expected = official_labels(np.asarray(bundle.dataobj))
        ground_truth = np.asarray(reference.dataobj)
        different = int(np.count_nonzero(actual != expected))
        union = int(np.count_nonzero((actual != 0) | (expected != 0)))
        row = {
            "case_id": case, "mode": mode, "same_grid": True,
            "official_header_units": bundle.header.get_xyzt_units()[0], "identical": different == 0,
            "voxels": actual.size, "different_voxels": different,
            "voxel_agreement": 1 - different / actual.size,
            "foreground_union_voxels": union,
            "foreground_label_agreement": 1 - different / union if union else 1.0,
        }
        for region, labels in REGION_LABELS.items():
            truth = np.isin(ground_truth, labels)
            row[f"official_{region}_dice"] = evaluate_region(np.isin(expected, labels), truth, reference.affine)["dice"]
            row[f"service_{region}_dice"] = evaluate_region(np.isin(actual, labels), truth, reference.affine)["dice"]
        rows.append({**row, "interpretation": LIMITATION})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("data/Task01_BrainTumour"))
    parser.add_argument("--predictions", type=Path, default=Path("data/phase-3b/predictions"))
    parser.add_argument("--workspace", type=Path, default=Path("data/phase-3b/official"))
    parser.add_argument("--per-case", type=Path, default=Path("docs/evidence/phase-3b/evaluation-per-case.csv"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--mode", choices=["released", "matched-roi", "matched-roi-fixed-kernels", "service-like"],
        default="released",
    )
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cuda")
    args = parser.parse_args()
    cases = lowest_whole_tumor_cases(args.per_case)
    official = run_official(args.dataset, cases, args.workspace.resolve(), args.mode, args.device)
    rows = compare_masks(args.dataset, args.predictions, official, cases, args.mode)
    write_csv(args.output, rows)
    for row in rows:
        print(f"{row['case_id']}: {row['different_voxels']} different voxels ({LIMITATION})")


if __name__ == "__main__":
    main()
