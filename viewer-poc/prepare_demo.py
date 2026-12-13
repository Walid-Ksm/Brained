"""Prepare the approved public Task01 FLAIR and expert mask for static serving."""
import sys
from pathlib import Path
import json
import shutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import nibabel as nib
from ai.brats import load_sequences
from ai.geometry import validate_mask, validate_sequences

source = ROOT / "data/Task01_BrainTumour"
target = ROOT / "data/viewer-poc"
metadata = json.loads((source / "dataset.json").read_text(encoding="utf-8"))
_, sequences = load_sequences(nib.load(source / "imagesTr/BRATS_457.nii.gz"), metadata)
mask = source / "labelsTr/BRATS_457.nii.gz"
validate_mask(nib.load(mask), validate_sequences(sequences))
target.mkdir(parents=True, exist_ok=True)
nib.save(sequences["FLAIR"], target / "flair.nii.gz")
shutil.copyfile(mask, target / "mask.nii.gz")
