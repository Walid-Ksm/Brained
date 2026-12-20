"""Freeze a mask-guided classifier configuration on Cheng development patients."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import h5py
import nibabel as nib
import numpy as np
import torch

from model import ChengClassifier, LABELS, axial_planes, crop_masked_slice, logits_for, prepare_slice

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ai.brats import load_sequences

CHECKSUM = "efd8bb5b8a1ccf788a7f2acb2070478e047fe6cf2c994570e5aa48e08d92c6c5"
TRAINED_SHA = "781da08a431d389000b0369efb5b296a25e2a753dfc193a209a6f3e38339fe89"
KS = (1, 3, 5)
MARGINS = (0.25, 0.5, 1.0)


def load_model():
    with Path("data/models/cheng-t1ce-cnn.pt").open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == CHECKSUM
        stream.seek(0)
        state = torch.load(stream, map_location="cpu", weights_only=True)
    model = ChengClassifier()
    model.load_state_dict(state["state_dict"])
    torch.set_num_threads(4)
    return model.eval()


def cheng_logits(model, selected, margins):
    directory = Path("data/cheng/source")
    manifest = json.loads((directory / "figshare-v8.json").read_text(encoding="utf-8-sig"))
    assert manifest["version"] == 8
    metadata, prepared = [], {None: [], **{margin: [] for margin in margins}}
    for file in manifest["files"]:
        if not file["name"].endswith(".zip"):
            continue
        path = directory / file["name"]
        with path.open("rb") as stream:
            assert hashlib.file_digest(stream, "md5").hexdigest() == file["computed_md5"]
        with ZipFile(path) as archive:
            for name in sorted(archive.namelist()):
                if not Path(name).stem.isdigit():
                    continue
                with h5py.File(io.BytesIO(archive.read(name))) as mat:
                    record = mat["cjdata"]
                    patient = "".join(chr(int(value)) for value in record["PID"][:].ravel()).strip()
                    if patient not in selected:
                        continue
                    image = np.asarray(record["image"][:].T, dtype=np.float32)
                    mask = np.asarray(record["tumorMask"][:].T, dtype=bool)
                    if not mask.any():
                        raise ValueError(f"Missing tumor annotation in {name}")
                    metadata.append((patient, int(record["label"][:].item()) - 1, int(mask.sum())))
                    prepared[None].append(prepare_slice(image))
                    for margin in margins:
                        prepared[margin].append(crop_masked_slice(image, mask, margin))
    assert {patient for patient, _, _ in metadata} == set(selected)
    predictions = {margin: np.concatenate([logits_for(model, batch[start:start + 64])
                                           for start in range(0, len(batch), 64)])
                   for margin, batch in prepared.items()}
    return metadata, predictions


def patient_metrics(metadata, logits, k=None):
    targets, scores = [], []
    for patient in sorted({row[0] for row in metadata}):
        indexes = [index for index, row in enumerate(metadata) if row[0] == patient]
        labels = {metadata[index][1] for index in indexes}
        assert len(labels) == 1
        if k is not None:
            indexes = sorted(indexes, key=lambda index: (-metadata[index][2], index))[:k]
        targets.append(labels.pop())
        scores.append(logits[indexes].mean(axis=0))
    targets, scores = np.asarray(targets), np.asarray(scores)
    predicted = scores.argmax(axis=1)
    probabilities = torch.from_numpy(scores).softmax(dim=1).numpy()
    confidence = probabilities.max(axis=1)
    from train import calibration_error
    matrix = np.zeros((3, 3), dtype=int)
    np.add.at(matrix, (targets, predicted), 1)
    actual, selected = matrix.sum(axis=1), matrix.sum(axis=0)
    tp = matrix.diagonal()
    return {"accuracy": float((targets == predicted).mean()),
            "macro_f1": float(np.divide(2 * tp, actual + selected, out=np.zeros(3), where=actual+selected > 0).mean()),
            "ece_10_bins": float(calibration_error(confidence, predicted == targets)),
            **{f"recall_{label}": float(tp[i] / actual[i]) for i, label in enumerate(LABELS)},
            "patients": len(targets)}


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["tune", "evaluate"])
    args = parser.parse_args()
    model = load_model()
    split = json.loads(Path("data/cheng/source/patient-split.json").read_text())
    train, test = set(split["train"]), set(split["test"])
    assert len(train) == 187 and len(test) == 46 and not train & test
    development = sorted(train, key=lambda patient: hashlib.sha256(f"462:{patient}".encode()).hexdigest())[:38]
    selection_path = Path("data/block-j-selection.json")
    output = Path("docs/evidence")
    if args.stage == "tune":
        metadata, predictions = cheng_logits(model, development, MARGINS)
        rows = [{"split": "development", "method": "full_slice_mean", "k": "", "margin": "",
                 **patient_metrics(metadata, predictions[None])}]
        for k in KS:
            for margin in MARGINS:
                rows.append({"split": "development", "method": "mask_topk", "k": k, "margin": margin,
                             **patient_metrics(metadata, predictions[margin], k)})
        best = max(rows[1:], key=lambda row: (row["macro_f1"], row["accuracy"], -row["k"], -row["margin"]))
        selection_path.write_text(json.dumps({"k": best["k"], "margin": best["margin"],
                                              "development": development, "rows": rows}, indent=2))
        print("Selected on development patients:", best, flush=True)
        return
    selection = json.loads(selection_path.read_text())
    assert set(selection["development"]) == set(development) and not set(development) & test
    k, margin = selection["k"], selection["margin"]
    metadata, predictions = cheng_logits(model, test, (margin,))
    rows = selection["rows"] + [
        {"split": "holdout", "method": "full_slice_mean", "k": "", "margin": "",
         **patient_metrics(metadata, predictions[None])},
        {"split": "holdout", "method": "mask_topk", "k": k, "margin": margin,
         **patient_metrics(metadata, predictions[margin], k)},
    ]
    write_csv(output / "block-j-cheng.csv", rows)
    print("Cheng holdout:", rows[-2:], flush=True)

    dataset = Path("data/Task01_BrainTumour")
    msd_metadata = json.loads((dataset / "dataset.json").read_text())
    cases = Path("ai/evaluation/msd_task01_holdout.txt").read_text().split()
    assert len(cases) == len(set(cases)) == 48
    cache = Path("data/nnunet-comparison") / f"3d_fullres-{TRAINED_SHA}"
    msd_rows = []
    for case in cases:
        record = json.loads((cache / f"{case}.json").read_text())
        assert record["weights_sha256"] == TRAINED_SHA
        _, sequences = load_sequences(nib.load(dataset / "imagesTr" / f"{case}.nii.gz"), msd_metadata)
        image = nib.as_closest_canonical(sequences["T1CE"])
        mask = nib.as_closest_canonical(nib.load(cache / f"{case}.nii.gz"))
        assert image.shape == mask.shape and np.allclose(image.affine, mask.affine)
        data = np.asarray(image.dataobj)
        central = prepare_slice(data[:, :, data.shape[2] // 2].T[::-1, :])
        before = logits_for(model, [central])[0]
        planes = axial_planes(data, np.asarray(mask.dataobj) != 0)
        after = (logits_for(model, [crop_masked_slice(i, m, margin) for i, m in planes[:k]]).mean(axis=0)
                 if planes else before)
        for method, scores in (("central_slice", before), ("mask_topk", after)):
            prediction = int(scores.argmax())
            msd_rows.append({"case": case, "reference": "glioma", "method": method,
                             "prediction": LABELS[prediction], "score": float(scores[prediction]),
                             "mask_slices": min(k, len(planes))})
    write_csv(output / "block-j-msd.csv", msd_rows)
    for method in ("central_slice", "mask_topk"):
        print(method, {label: sum(row["method"] == method and row["prediction"] == label for row in msd_rows)
                       for label in LABELS}, flush=True)


if __name__ == "__main__":
    main()
