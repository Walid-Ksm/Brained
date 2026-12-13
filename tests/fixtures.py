import gzip
import struct

SEQUENCES = ("T1", "T1CE", "T2", "FLAIR")


def nifti_fixture() -> bytes:
    """Build a synthetic, aligned 2 × 2 × 2 NIfTI-1 volume with millimetre units."""
    header = bytearray(352)
    struct.pack_into("<i", header, 0, 348)
    struct.pack_into("<8h", header, 40, 3, 2, 2, 2, 1, 1, 1, 1)
    struct.pack_into("<2h", header, 70, 2, 8)  # uint8
    struct.pack_into("<8f", header, 76, *(1.0,) * 8)
    struct.pack_into("<f", header, 108, 352.0)
    header[123] = 2  # millimetres
    struct.pack_into("<h", header, 254, 1)  # scanner anatomical sform
    struct.pack_into("<12f", header, 280, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)
    header[344:348] = b"n+1\0"
    return bytes(header) + bytes(8)


def exam_files() -> dict[str, tuple[str, bytes]]:
    image = nifti_fixture()
    files = {sequence: (f"{sequence}.nii", image) for sequence in SEQUENCES}
    files["FLAIR"] = ("FLAIR.nii.gz", gzip.compress(image, mtime=0))
    return files
