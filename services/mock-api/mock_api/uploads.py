import hashlib
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from typing import BinaryIO

import nibabel as nib

from ai.geometry import GeometryError, validate_volume


def read_nifti(stream: BinaryIO, filename: str, sequence: str):
    filename = filename.lower()
    if not filename.endswith((".nii", ".nii.gz")):
        raise GeometryError("UNSUPPORTED_FORMAT", "Upload a single-file NIfTI (.nii or .nii.gz).")
    suffix = ".nii.gz" if filename.endswith(".nii.gz") else ".nii"
    with TemporaryDirectory() as directory:
        path = Path(directory) / ("sequence" + suffix)
        with path.open("wb") as output:
            shutil.copyfileobj(stream, output)
        try:
            image = nib.load(path)
            validate_volume(image, sequence)
        except (nib.filebasedimages.ImageFileError, OSError, EOFError) as error:
            raise GeometryError("UNSUPPORTED_FORMAT", f"{sequence}: unreadable NIfTI file.") from error
        stream.seek(0)
        return image, hashlib.file_digest(stream, "sha256").hexdigest()
