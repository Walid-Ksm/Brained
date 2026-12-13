import argparse
import csv
import json
from pathlib import Path
from statistics import mean, pstdev
from tempfile import TemporaryDirectory

import nibabel as nib
import numpy as np

from ai.brats import REGION_LABELS
from ai.geometry import validate_mask, validate_sequences, validate_volume
from ai.segmentation import DEFAULT_ROI, InferenceConfig, Segmenter, load_msd_case
from .metrics import evaluate_region
from .visualize import save_dice_boxplot, save_worst_case

HOLDOUT_PATH = Path(__file__).with_name("msd_task01_holdout.txt")
LIMITATION = "possibly optimistic"
METRICS = ("dice", "hd95_mm", "relative_volume_error")


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def summarize(rows):
    summary = []
    for region in REGION_LABELS:
        region_rows = [row for row in rows if row["region"] == region]
        for metric in METRICS:
            values = [row[metric] for row in region_rows if row[metric] is not None]
            summary.append({
                "region": region, "metric": metric, "cases": len(region_rows), "defined": len(values),
                "mean": mean(values) if values else None, "std": pstdev(values) if values else None,
                "interpretation": LIMITATION,
            })
    return summary


def evaluate(dataset, predictions, cases):
    allowed = set(HOLDOUT_PATH.read_text().split())
    if not cases or len(cases) != len(set(cases)) or set(cases) - allowed:
        raise ValueError("Select one or more distinct IDs from the fixed MSD holdout list.")
    rows = []
    for case in cases:
        reference = nib.load(dataset / "labelsTr" / f"{case}.nii.gz")
        prediction = nib.load(predictions / f"{case}.nii.gz")
        validate_volume(reference, "Expert reference")
        validate_mask(prediction, reference)
        labels = np.asarray(reference.dataobj)
        predicted = np.asarray(prediction.dataobj)
        if any(not np.isin(np.unique(mask), [0, 1, 2, 3]).all() for mask in (labels, predicted)):
            raise ValueError(f"{case}: mask contains labels outside the Task01 IDs 0–3.")
        for name, ids in REGION_LABELS.items():
            result = evaluate_region(np.isin(predicted, ids), np.isin(labels, ids), reference.affine)
            rows.append({"case_id": case, "region": name, **result, "interpretation": LIMITATION})
    return rows


def main():
    parser = argparse.ArgumentParser(description="Score predictions on the fixed MSD Task01 holdout.")
    parser.add_argument("--dataset", type=Path, default=Path("data/Task01_BrainTumour"))
    parser.add_argument("--predictions", type=Path, default=Path("data/phase-3/heldout-predictions"))
    parser.add_argument("--output", type=Path, default=Path("docs/evidence/phase-3"))
    parser.add_argument("--figure", type=Path, default=Path("data/phase-3/worst-observed-case.png"))
    parser.add_argument("--dice-boxplot", type=Path)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--case", nargs="+")
    selection.add_argument("--all-held-out", action="store_true")
    parser.add_argument("--infer", action="store_true")
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--require-cuda", action="store_true", help="Fail the run if any inference falls back to CPU.")
    parser.add_argument("--roi", type=int, nargs=3, default=DEFAULT_ROI)
    args = parser.parse_args()
    allowed = set(HOLDOUT_PATH.read_text().split())
    cases = sorted(allowed) if args.all_held_out else args.case
    if len(cases) != len(set(cases)) or set(cases) - allowed:
        parser.error("Select distinct IDs from the fixed MSD holdout list.")
    if args.require_cuda and (not args.infer or args.device != "cuda"):
        parser.error("--require-cuda requires --infer --device cuda.")
    metadata = json.loads((args.dataset / "dataset.json").read_text(encoding="utf-8"))
    runtime = []
    if args.infer:
        import torch

        torch.set_num_threads(4)
        model = Segmenter(InferenceConfig(args.device, tuple(args.roi)))
        args.predictions.mkdir(parents=True, exist_ok=True)
        for case in cases:
            path = args.predictions / f"{case}.nii.gz"
            sequences = load_msd_case(args.dataset, case, metadata)
            with TemporaryDirectory(dir=args.predictions) as work:
                staged = Path(work) / path.name
                record = model.predict(sequences, staged)
                if args.require_cuda and record["effective_device"] != "cuda":
                    raise RuntimeError(f"{case} fell back from CUDA: {record['fallback_reason']}")
                staged.replace(path)
            runtime.append({"case_id": case, **record})
            print(f"Predicted {case} on {record['effective_device']}", flush=True)
        (args.predictions / "provenance.json").write_text(json.dumps(runtime, indent=2), encoding="utf-8")
    rows = evaluate(args.dataset, args.predictions, cases)
    write_csv(args.output / "evaluation-per-case.csv", rows)
    write_csv(args.output / "evaluation-summary.csv", summarize(rows))
    if args.dice_boxplot:
        save_dice_boxplot(rows, args.dice_boxplot, LIMITATION)
    worst = min((row for row in rows if row["region"] == "whole_tumor"), key=lambda row: row["dice"])
    case = worst["case_id"]
    sequences = load_msd_case(args.dataset, case, metadata)
    reference = nib.load(args.dataset / "labelsTr" / f"{case}.nii.gz")
    prediction = nib.load(args.predictions / f"{case}.nii.gz")
    validate_mask(reference, validate_sequences(sequences))
    save_worst_case(
        sequences["FLAIR"], reference, prediction, case, worst["dice"], args.figure,
        interpretation=LIMITATION,
    )
    print(f"Scored {len(cases)} cases ({LIMITATION}). Lowest whole-tumor Dice: {case} ({worst['dice']:.3f}).")


if __name__ == "__main__":
    main()
