"""CPU training and one evaluation on a fixed, stratified patient holdout."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from model import ChengClassifier, LABELS, PREPROCESSING, VERSION, prepare_slice

SEED = 462


def load_cheng(directory):
    manifest = json.loads((directory / "figshare-v8.json").read_text(encoding="utf-8-sig"))
    files = [file for file in manifest["files"] if file["name"].endswith(".zip")]
    if manifest["version"] != 8 or len(files) != 4:
        raise ValueError("Expected the four original Cheng Figshare v8 archives")

    images, labels, patients, hashes = [], [], [], []
    for file in files:
        path = directory / file["name"]
        with path.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "md5").hexdigest()
        if path.stat().st_size != file["size"] or checksum != file["computed_md5"]:
            raise ValueError(f"Figshare checksum mismatch for {path.name}")
        with ZipFile(path) as archive:
            names = sorted(name for name in archive.namelist() if Path(name).stem.isdigit())
            for name in names:
                with h5py.File(io.BytesIO(archive.read(name))) as mat:
                    record = mat["cjdata"]
                    patient = "".join(chr(int(value)) for value in record["PID"][:].ravel()).strip()
                    label = int(record["label"][:].item()) - 1
                    if not patient or not 0 <= label < len(LABELS):
                        raise ValueError(f"Missing patient ID or unknown class in {name}")
                    image = np.asarray(record["image"][:].T, dtype="<f4", order="C")
                    hashes.append(hashlib.sha256(image.tobytes()).hexdigest())
                    images.append(prepare_slice(image))
                    labels.append(label)
                    patients.append(patient)
    if len(images) != 3064 or len(set(patients)) != 233:
        raise ValueError(f"Cheng metadata counts differ: {len(images)} slices, {len(set(patients))} patients")
    return np.asarray(images), np.asarray(labels), np.asarray(patients), np.asarray(hashes)


def patient_split(patients, labels, hashes):
    patient_classes = {}
    for patient, label in zip(patients, labels):
        if patient_classes.setdefault(patient, label) != label:
            raise ValueError("A patient has conflicting source labels")
    random = np.random.default_rng(SEED)
    train, test = [], []
    for label in range(len(LABELS)):
        group = sorted(patient for patient, value in patient_classes.items() if value == label)
        if len(group) < 2:
            raise ValueError("Every class needs patients in both partitions")
        shuffled = random.permutation(group).tolist()
        count = max(1, round(len(group) * 0.2))
        test.extend(shuffled[:count])
        train.extend(shuffled[count:])
    train_rows, test_rows = np.isin(patients, train), np.isin(patients, test)
    if set(hashes[train_rows]) & set(hashes[test_rows]):
        raise ValueError("Exact duplicate slices cross the patient holdout")
    return train_rows, test_rows, train, test


def calibration_error(confidence, correct):
    bins = np.minimum(np.floor(confidence * 10).astype(int), 9)
    error = 0.0
    for index in range(10):
        selected = bins == index
        if selected.any():
            error += selected.mean() * abs(correct[selected].mean() - confidence[selected].mean())
    return error


def evaluate(model, loader, evidence, patients, train_rows, test_rows):
    logits, targets = [], []
    with torch.inference_mode():
        for batch, label in loader:
            logits.append(model(batch))
            targets.extend(label.tolist())
    probabilities = torch.cat(logits).softmax(dim=1)
    confidence, predicted = (part.numpy() for part in probabilities.max(dim=1))
    targets = np.asarray(targets)
    classes = list(range(len(LABELS)))
    matrix = np.zeros((len(LABELS), len(LABELS)), dtype=int)
    np.add.at(matrix, (targets, predicted), 1)
    true_positives = matrix.diagonal()
    actual = matrix.sum(axis=1)
    selected = matrix.sum(axis=0)
    recalls = true_positives / actual
    scores = [
        ("accuracy", "overall", (predicted == targets).mean()),
        ("macro_f1", "overall", (2 * true_positives / (actual + selected)).mean()),
        ("ece_10_bins", "overall", calibration_error(confidence, predicted == targets)),
        ("slices", "train", int(train_rows.sum())),
        ("slices", "test", int(test_rows.sum())),
        ("patients", "train", len(set(patients[train_rows]))),
        ("patients", "test", len(set(patients[test_rows]))),
        *(("recall", label, score) for label, score in zip(LABELS, recalls)),
    ]
    evidence.mkdir(parents=True, exist_ok=True)
    with (evidence / "metrics.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("metric", "group", "value"))
        writer.writerows(scores)

    figure, axes = plt.subplots(figsize=(7, 5), layout="constrained")
    axes.imshow(matrix, cmap="Blues")
    for row in classes:
        for column in classes:
            count = matrix[row, column]
            axes.text(column, row, str(count), ha="center", va="center",
                      color="white" if count > matrix.max() / 2 else "black")
    names = ["Meningioma", "Glioma", "Pituitary tumor"]
    axes.set(xticks=classes, yticks=classes, xticklabels=names, yticklabels=names,
             xlabel="Predicted class", ylabel="Reference class",
             title="Cheng v8 · held-out patients · slice counts")
    figure.savefig(evidence / "confusion-matrix.png", dpi=140)
    plt.close(figure)
    for metric, group, value in scores:
        print(f"{metric} {group}: {value:.4g}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/cheng"))
    parser.add_argument("--weights", type=Path, default=Path("data/models/cheng-t1ce-cnn.pt"))
    parser.add_argument("--evidence", type=Path, default=Path("docs/evidence/phase-6"))
    parser.add_argument("--epochs", type=int, default=12)
    options = parser.parse_args()
    if options.epochs < 1:
        parser.error("--epochs must be positive")

    torch.manual_seed(SEED)
    torch.set_num_threads(4)
    images, labels, patients, hashes = load_cheng(options.data)
    train_rows, test_rows, train, test = patient_split(patients, labels, hashes)
    (options.data / "patient-split.json").write_text(
        json.dumps({"seed": SEED, "train": train, "test": test}, indent=2) + "\n", encoding="utf-8",
    )

    def batches(rows, shuffle=False):
        dataset = TensorDataset(torch.from_numpy(images[rows, None]), torch.from_numpy(labels[rows]))
        return DataLoader(dataset, batch_size=64, shuffle=shuffle)

    model = ChengClassifier()
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
    loss = nn.CrossEntropyLoss()
    train_batches = batches(train_rows, shuffle=True)
    for epoch in range(options.epochs):
        model.train()
        running_loss = 0.0
        for image, label in train_batches:
            optimizer.zero_grad(set_to_none=True)
            batch_loss = loss(model(image), label)
            batch_loss.backward()
            optimizer.step()
            running_loss += batch_loss.item() * len(label)
        print(f"Epoch {epoch + 1}/{options.epochs} train loss {running_loss / train_rows.sum():.4f}", flush=True)

    options.weights.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": model.state_dict(), "version": VERSION, "preprocessing": PREPROCESSING}, options.weights)
    with options.weights.open("rb") as stream:
        print("Weights SHA-256", hashlib.file_digest(stream, "sha256").hexdigest())
    evaluate(model.eval(), batches(test_rows), options.evidence, patients, train_rows, test_rows)


if __name__ == "__main__":
    main()
