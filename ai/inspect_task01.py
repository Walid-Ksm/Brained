import argparse
import csv
import json
from pathlib import Path

import nibabel as nib
import numpy as np
from PIL import Image, ImageDraw

from .geometry import validate_mask, validate_sequences
from .measures import NearestPoints, STRUCTURE_MASKS, max_diameter_mm, nearest_structure_points, region_volumes_cm3

DATASET = Path("data/Task01_BrainTumour")
OUTPUT = Path("data/phase-1")
MODALITY_NAMES = {"flair": "FLAIR", "t1w": "T1", "t1gd": "T1CE", "t2w": "T2"}
COLORS = [(100, 185, 255), (255, 208, 88), (255, 107, 133)]


def load_sequences(image, metadata):
    channels = {int(index): MODALITY_NAMES[name.lower()] for index, name in metadata["modality"].items()}
    if image.ndim != 4 or set(channels) != set(range(image.shape[3])) or len(channels) != 4:
        raise ValueError("Expected one 4D Task01 image with exactly the four declared channels.")
    if set(channels.values()) != set(MODALITY_NAMES.values()):
        raise ValueError("Task01 metadata must declare each sequence exactly once.")
    return channels, {name: image.slicer[..., index] for index, name in channels.items()}


def save_overlay(image, label_image, tumor_labels, case_id, *, nearest: NearestPoints | None = None, surface=None):
    canonical_image = nib.as_closest_canonical(image)
    flair = np.asanyarray(canonical_image.dataobj)
    mask = np.asanyarray(nib.as_closest_canonical(label_image).dataobj)
    tumor = np.isin(mask, list(tumor_labels))
    axial = nearest.tumor_voxel[2] if nearest else int(np.count_nonzero(tumor, axis=(0, 1)).argmax())
    gray = flair[:, :, axial].T[::-1]
    labels = mask[:, :, axial].T[::-1]
    signal = gray[gray != 0]
    lo, hi = np.percentile(signal, [1, 99]) if signal.size else (0.0, 1.0)
    gray = np.clip((gray - lo) / (hi - lo if hi > lo else 1), 0, 1) * 255
    overlay = np.repeat(gray[:, :, None], 3, axis=2)
    for label, color in zip(tumor_labels, COLORS, strict=True):
        region = labels == label
        overlay[region] = 0.52 * overlay[region] + 0.48 * np.asarray(color)
    if surface is not None:
        orientation = nib.orientations.io_orientation(label_image.affine)
        boundary = nib.orientations.apply_orientation(surface, orientation)[:, :, axial].T[::-1]
        overlay[boundary] = 0.45 * overlay[boundary] + 0.55 * np.asarray([38, 218, 175])

    panel = Image.fromarray(overlay.astype(np.uint8))
    spacing = canonical_image.header.get_zooms()
    height = max(1, round(480 * panel.height * spacing[1] / (panel.width * spacing[0])))
    panel = panel.resize((480, height), Image.Resampling.NEAREST)
    caption_space = 48 if nearest else 0
    canvas = Image.new("RGB", (512, height + 164 + caption_space), (17, 23, 35))
    draw = ImageDraw.Draw(canvas)
    draw.text((16, 13), f"{case_id}  |  FLAIR axial slice {axial}", fill="white", font_size=20)
    draw.text((16, 40), "MSD Task01 expert tumor labels  |  CC BY-SA 4.0", fill="#c4cfdf", font_size=15)
    canvas.paste(panel, (16, 64))
    for row, ((_, name), color) in enumerate(zip(tumor_labels.items(), COLORS, strict=True)):
        y = height + 77 + 25 * row
        draw.rectangle((16, y, 29, y + 13), fill=color)
        draw.text((38, y - 2), name, fill="white", font_size=16)
    suffix = "overlay"
    if nearest:
        suffix = "brain-surface"
        mark_nearest_points(draw, nearest, labels.shape, height)
    canvas.save(OUTPUT / f"{case_id}-{suffix}.png")
    return axial


def mark_nearest_points(draw, nearest: NearestPoints, shape, height):
    rows, columns = shape
    points = [
        (16 + (x + 0.5) * 480 / columns, 64 + (rows - y - 0.5) * height / rows)
        for x, y, _ in (nearest.tumor_voxel, nearest.structure_voxel)
    ]
    surface_color = "#26daaf"
    draw.line(points, fill="white", width=2)
    for (x, y), radius, color in zip(points, (4, 8), ("white", surface_color), strict=True):
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), outline=color, width=2)
    description = "White: tumor  |  Green: derived brain surface"
    if nearest.tumor_voxel == nearest.structure_voxel:
        description = "Concentric markers: tumor and surface share a voxel"
    elif nearest.tumor_voxel[2] != nearest.structure_voxel[2]:
        description = f"Green: surface projected from axial slice {nearest.structure_voxel[2]}"
    draw.text((16, height + 152), f"Nearest voxel centres  |  {nearest.distance_mm:.3f} mm", fill="white", font_size=16)
    draw.text((16, height + 176), description, fill=surface_color, font_size=14)


def summarize(image):
    units, temporal_units = image.header.get_xyzt_units()
    summary = {
        "shape": image.shape,
        "affine": image.affine.tolist(),
        "spacing": [float(value) for value in image.header.get_zooms()[:3]],
        "spatial_units": units,
    }
    if image.ndim == 4:
        summary["header_temporal_units"] = temporal_units
    return summary


def inspect_case(case_id, entry, metadata, tumor_labels):
    image = nib.load(DATASET / entry["image"])
    label_image = nib.load(DATASET / entry["label"])
    channels, sequences = load_sequences(image, metadata)
    geometry = {
        "case": case_id,
        "channel_map": channels,
        "packed_image": summarize(image),
        "sequences": {name: summarize(sequence) for name, sequence in sequences.items()},
        "expert_ground_truth": summarize(label_image),
    }
    validate_mask(label_image, validate_sequences(sequences))
    label_values = np.asanyarray(label_image.dataobj)
    if not np.isin(np.unique(label_values), [0, *tumor_labels]).all():
        raise ValueError(f"{case_id}: mask contains label IDs absent from dataset.json.")
    total, volumes = region_volumes_cm3(label_values, label_image.affine, tumor_labels)
    tumor = np.isin(label_values, list(tumor_labels))
    diameter = max_diameter_mm(tumor, label_image.affine)
    structure_name = "brain_surface"
    surface = STRUCTURE_MASKS[structure_name](sequence.dataobj for sequence in sequences.values())
    nearest = nearest_structure_points(tumor, surface, label_image.affine)
    distance = nearest.distance_mm if nearest else None
    geometry["distances_mm"] = [{"structure": structure_name, "distance_mm": distance}]
    if nearest:
        geometry["brain_surface_nearest_ras_voxels"] = {
            "tumor": nearest.tumor_voxel,
            "surface": nearest.structure_voxel,
        }
        save_overlay(sequences["FLAIR"], label_image, tumor_labels, case_id, nearest=nearest, surface=surface)
    geometry["largest_tumor_slice_axial_ras"] = save_overlay(
        sequences["FLAIR"], label_image, tumor_labels, case_id
    )
    geometry["max_diameter_mm"] = diameter
    print(json.dumps(geometry, indent=2))
    (OUTPUT / f"{case_id}-geometry.json").write_text(json.dumps(geometry, indent=2) + "\n", encoding="utf-8")
    rows = [(case_id, label, tumor_labels[label], volume) for label, volume in volumes.items()]
    return [*rows, (case_id, "union", "whole tumor and edema", total)], (case_id, structure_name, distance)


def main():
    parser = argparse.ArgumentParser(description="Inspect one to three MSD Task01 training cases.")
    parser.add_argument("--case", nargs="+", required=True, metavar="ID")
    args = parser.parse_args()
    if not 1 <= len(args.case) <= 3 or len(set(args.case)) != len(args.case):
        parser.error("Provide one to three unique training case IDs.")

    metadata = json.loads((DATASET / "dataset.json").read_text(encoding="utf-8"))
    training = {
        Path(entry["image"]).name.removesuffix(".nii.gz"): entry
        for entry in metadata["training"]
        if Path(entry["image"]).parts[0] == "imagesTr" and Path(entry["label"]).parts[0] == "labelsTr"
    }
    if any(case_id not in training for case_id in args.case):
        parser.error("Each case must be listed with an imagesTr image and labelsTr mask in dataset.json.")
    labels = {int(label): name for label, name in metadata["labels"].items()}
    if labels.pop(0, None) != "background" or len(labels) != len(COLORS):
        raise ValueError("Expected background and three foreground labels in the Task01 metadata.")

    OUTPUT.mkdir(parents=True, exist_ok=True)
    results = [inspect_case(case_id, training[case_id], metadata, labels) for case_id in args.case]
    with (
        (OUTPUT / "volumes.csv").open("w", encoding="utf-8", newline="") as volumes_file,
        (OUTPUT / "distances.csv").open("w", encoding="utf-8", newline="") as distances_file,
    ):
        volumes = csv.writer(volumes_file)
        distances = csv.writer(distances_file)
        volumes.writerow(["case_id", "label_id", "region", "volume_cm3"])
        distances.writerow(["case_id", "structure", "distance_mm"])
        for volume_rows, distance_row in results:
            volumes.writerows(volume_rows)
            distances.writerow(distance_row)


if __name__ == "__main__":
    main()
