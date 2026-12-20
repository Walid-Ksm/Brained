"""Compare MONAI and the trained notebook model on the full frozen holdout."""

import argparse
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from ai.evaluation.run import evaluate, write_csv, HOLDOUT_PATH
from ai.nnunet_backend import NNUNetSegmenter, PREPROCESSING
from ai.segmentation import (
    MODEL, VERSION, WEIGHTS_SHA256, PREPROCESSING_VERSION,
    InferenceConfig, Segmenter, load_msd_case,
)


def score_case(dataset, directory, case, details, interpretation):
    rows = evaluate(dataset, directory, [case])
    for row in rows:
        row.update(model=details["model"], version=details["version"],
                   weights_sha256=details["weights_sha256"],
                   inference_seconds=details["inference_seconds"],
                   effective_device=details["effective_device"],
                   interpretation=interpretation)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("data/Task01_BrainTumour"))
    parser.add_argument("--output", type=Path, default=Path("docs/evidence/phase-3/nnunet-comparison"))
    parser.add_argument("--monai-predictions", type=Path, help="Reuse the recorded Phase 3b MONAI predictions and timings.")
    parser.add_argument("--cache", type=Path, default=Path("data/nnunet-comparison"))
    args = parser.parse_args()
    trained = NNUNetSegmenter.from_environment()
    if not trained.archive.is_file():
        parser.error("Place the trained notebook ZIP in data/weights/nnunet.zip first.")
    if not re.fullmatch(r"[a-fA-F0-9]{64}", trained.checksum):
        parser.error("Set SEG_NNUNET_SHA256 to the notebook's SHA-256.")
    if trained.config not in {"2d", "3d_fullres"}:
        parser.error("Choose the trained 2d or 3d_fullres configuration.")
    metadata = json.loads((args.dataset / "dataset.json").read_text(encoding="utf-8"))
    cases = HOLDOUT_PATH.read_text().split()
    assert len(cases) == len(set(cases)) == 48
    rows = []
    cache = args.cache / f"{trained.config}-{trained.checksum.lower()}"
    cache.mkdir(parents=True, exist_ok=True)
    for index, case in enumerate(cases, 1):
        record = cache / f"{case}.json"
        mask = cache / f"{case}.nii.gz"
        if record.is_file() and mask.is_file():
            details = json.loads(record.read_text(encoding="utf-8"))
            if (details["weights_sha256"] != trained.checksum.lower() or details["model"] != "nnunetv2"
                    or details["preprocessing_version"] != PREPROCESSING):
                raise ValueError(f"Unexpected cached model for {case}")
        else:
            details = trained.predict(load_msd_case(args.dataset, case, metadata), mask)
            temporary_record = record.with_suffix(".partial")
            temporary_record.write_text(json.dumps(details), encoding="utf-8")
            temporary_record.replace(record)
        rows.extend(score_case(args.dataset, cache, case, details, "fixed MSD holdout"))
        print(f"nnU-Net {index}/{len(cases)} {case}: {details['inference_seconds']:.2f}s", flush=True)

    if args.monai_predictions:
        records = json.loads((args.monai_predictions / "provenance.json").read_text(encoding="utf-8"))
        by_case = {record["case_id"]: record for record in records}
        if len(records) != len(cases) or set(by_case) != set(cases):
            raise ValueError("MONAI provenance must cover exactly the same holdout")
        for case in cases:
            details = by_case[case]
            if (details["model"], details["version"], details["weights_sha256"],
                    details["preprocessing_version"]) != (MODEL, VERSION, WEIGHTS_SHA256, PREPROCESSING_VERSION):
                raise ValueError(f"Unexpected MONAI provenance for {case}")
            rows.extend(score_case(args.dataset, args.monai_predictions, case, details, "possibly optimistic"))
        print("Reused all 48 verified MONAI Phase 3b predictions", flush=True)
    else:
        model = Segmenter(InferenceConfig())
        with TemporaryDirectory() as directory:
            for index, case in enumerate(cases, 1):
                path = Path(directory)
                details = model.predict(load_msd_case(args.dataset, case, metadata), path / f"{case}.nii.gz")
                rows.extend(score_case(args.dataset, path, case, details, "possibly optimistic"))
                print(f"MONAI {index}/{len(cases)} {case}: {details['inference_seconds']:.2f}s", flush=True)
    args.output.mkdir(parents=True, exist_ok=True)
    write_csv(args.output / "comparison.csv", rows)
    import matplotlib.pyplot as plt
    figure, axes = plt.subplots(1, 3, figsize=(10, 3), layout="constrained")
    for axis, region in zip(axes, ("whole_tumor", "tumor_core", "enhancing_tumor")):
        axis.boxplot([[row["dice"] for row in rows if row["model"] == name and row["region"] == region]
                      for name in ("brats_mri_segmentation", "nnunetv2")])
        axis.set_xticks([1, 2], ["MONAI*", "nnU-Net"])
        axis.set(title=region.replace("_", " "), ylim=(0, 1.05), ylabel="Dice")
    figure.suptitle("Fixed Task01 holdout · *MONAI metrics possibly optimistic")
    figure.savefig(args.output / "dice.png", dpi=150)
    plt.close(figure)


if __name__ == "__main__":
    main()
