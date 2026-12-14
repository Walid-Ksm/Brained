"""Compare MONAI and the trained notebook model on the full frozen holdout."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ai.evaluation.run import evaluate, write_csv, HOLDOUT_PATH
from ai.nnunet_backend import NNUNetSegmenter
from ai.segmentation import InferenceConfig, Segmenter, load_msd_case


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("data/Task01_BrainTumour"))
    parser.add_argument("--output", type=Path, default=Path("docs/evidence/phase-3/nnunet-comparison"))
    args = parser.parse_args()
    trained = NNUNetSegmenter.from_environment()
    if not trained.archive.is_file():
        parser.error("Place the trained notebook ZIP in data/weights/nnunet.zip first.")
    metadata = json.loads((args.dataset / "dataset.json").read_text(encoding="utf-8"))
    cases = HOLDOUT_PATH.read_text().split()
    assert len(cases) == len(set(cases)) == 48
    rows = []
    for model in (trained, Segmenter(InferenceConfig())):
        with TemporaryDirectory() as directory:
            for case in cases:
                path = Path(directory)
                details = model.predict(load_msd_case(args.dataset, case, metadata), path / f"{case}.nii.gz")
                metrics = evaluate(args.dataset, path, [case])
                for row in metrics:
                    row.update(model=details["model"], version=details["version"],
                               weights_sha256=details["weights_sha256"], inference_seconds=details["inference_seconds"])
                    if model is trained:
                        row["interpretation"] = "fixed MSD holdout"
                rows.extend(metrics)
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
