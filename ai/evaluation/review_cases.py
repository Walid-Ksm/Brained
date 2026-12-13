"""Save comparable FLAIR panels for the three lowest whole-tumor Dice cases."""

import argparse
import csv
import json
from pathlib import Path

import nibabel as nib
import numpy as np

from ai.geometry import require_same_grid, validate_mask
from ai.segmentation import load_msd_case
from .compare_bundle import lowest_whole_tumor_cases, official_labels
from .run import LIMITATION
from .visualize import save_case_review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("data/Task01_BrainTumour"))
    parser.add_argument("--predictions", type=Path, default=Path("data/phase-3b/predictions"))
    parser.add_argument("--official", type=Path, default=Path("data/phase-3b/official/released"))
    parser.add_argument("--evidence", type=Path, default=Path("docs/evidence/phase-3b"))
    parser.add_argument("--output", type=Path, default=Path("data/phase-3b/case-figures"))
    args = parser.parse_args()
    cases = lowest_whole_tumor_cases(args.evidence / "evaluation-per-case.csv")
    with (args.evidence / "bundle-released-comparison.csv").open(newline="", encoding="utf-8") as source:
        scores = {row["case_id"]: row for row in csv.DictReader(source)}
    metadata = json.loads((args.dataset / "dataset.json").read_text(encoding="utf-8"))

    for case in cases:
        images = load_msd_case(args.dataset, case, metadata)
        expert = nib.load(args.dataset / "labelsTr" / f"{case}.nii.gz")
        service = nib.load(args.predictions / f"{case}.nii.gz")
        official = nib.load(args.official / f"{case}_T1CE_seg.nii.gz")
        require_same_grid(images["FLAIR"], expert, "Expert mask")
        validate_mask(service, expert)
        require_same_grid(expert, official, "Official mask")
        flair, expert_mask, service_mask, official_mask = (
            np.asarray(nib.as_closest_canonical(image).dataobj)
            for image in (images["FLAIR"], expert, service, official)
        )
        scores_for_case = scores[case]
        service_dice = float(scores_for_case["service_whole_tumor_dice"])
        official_dice = float(scores_for_case["official_whole_tumor_dice"])
        title = f"{case} | Whole-tumor Dice {service_dice:.3f} (service), {official_dice:.3f} (official)"
        path = args.output / f"{case}.png"
        axial = save_case_review(
            flair, expert_mask, service_mask, official_labels(official_mask), title, LIMITATION, path
        )
        print(f"{case}: axial slice {axial} -> {path}")


if __name__ == "__main__":
    main()
