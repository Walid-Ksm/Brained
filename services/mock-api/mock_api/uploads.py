import gzip
import hashlib
import struct
import zlib
from typing import BinaryIO


def check_nifti(stream: BinaryIO, filename: str) -> str | None:
    """Return the upload checksum when the extension and NIfTI header agree."""
    filename = filename.lower()
    try:
        if filename.endswith(".nii.gz"):
            with gzip.GzipFile(fileobj=stream, mode="rb") as compressed:
                header = compressed.read(544)
        elif filename.endswith(".nii"):
            header = stream.read(544)
        else:
            return None
    except (OSError, EOFError, zlib.error):
        return None

    if len(header) < 352:
        return None
    sizes = {struct.unpack_from("<i", header)[0], struct.unpack_from(">i", header)[0]}
    nifti1 = 348 in sizes and header[344:348] == b"n+1\0"
    nifti2 = 540 in sizes and len(header) >= 544 and header[4:12] == b"n+2\0\r\n\x1a\n"
    if not (nifti1 or nifti2):
        return None

    stream.seek(0)
    return hashlib.file_digest(stream, "sha256").hexdigest()
