"""Read a small LUMIERE ZIP64 subset via verified HTTP byte ranges."""

import argparse
from datetime import date, timedelta
import io
import json
import math
import os
from pathlib import Path
import re
import subprocess
from urllib.request import Request, urlopen
from uuid import NAMESPACE_URL, uuid5
from zipfile import ZipFile

import httpx

ARCHIVE_URL = "https://ndownloader.figshare.com/files/38249697?download=1"
ARCHIVE_BYTES = 32565467707
REGIONS = {"Necrotic_NonEnhancing", "Enhancing_Core", "Edema_Compartment"}
DEMO_PATIENT = "patient-lumiere-demo"
MODEL = "LUMIERE-v202211-DeepBraTumIA-automated"
ORIGIN = date(2000, 1, 1)


class ArchiveRanges(io.RawIOBase):
    def __init__(self, url=ARCHIVE_URL, size=ARCHIVE_BYTES):
        self.url = url
        self.size = size
        self.position = 0
        self.bytes_downloaded = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=io.SEEK_SET):
        origin = {io.SEEK_SET: 0, io.SEEK_CUR: self.position, io.SEEK_END: self.size}[whence]
        position = origin + offset
        if position < 0:
            raise OSError("Cannot seek before the LUMIERE archive")
        self.position = position
        return position

    def read(self, length=-1):
        remaining = max(0, self.size - self.position)
        length = remaining if length < 0 else min(length, remaining)
        if not length:
            return b""
        if length > 8 * 1024 * 1024:
            raise OSError("Archive request exceeds the small subset transfer limit")
        start = self.position
        end = start + length - 1
        target = f"{self.url}&part={start}-{end}"
        request = Request(target, headers={"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"})
        with urlopen(request, timeout=30) as response:
            if response.status != 206 or response.headers.get("Content-Range") != f"bytes {start}-{end}/{self.size}":
                raise OSError("Figshare did not return the requested byte range")
            payload = response.read(length + 1)
        if len(payload) != length:
            raise OSError("Incomplete LUMIERE archive response")
        self.position += length
        self.bytes_downloaded += length
        return payload


def measurements(archive, subject, visits):
    pattern = re.compile(rf"Imaging/{re.escape(subject)}/(week-(\d{{3}})(?:-\d+)?)/"
                         r"DeepBraTumIA-segmentation/atlas/segmentation/measured_volumes_in_mm3\.json")
    members = {}
    for path in sorted(archive.namelist()):
        match = pattern.fullmatch(path)
        if match:
            members.setdefault(int(match[2]), (match[1], path))
    if len(members) < visits:
        raise ValueError(f"{subject} has fewer than {visits} distinct visit weeks with released volumes")
    rows = []
    for week, (session, path) in sorted(members.items())[:visits]:
        volumes = json.loads(archive.read(path))
        if set(volumes) != REGIONS or any(type(v) not in (int, float) or not math.isfinite(v) or v < 0
                                          for v in volumes.values()):
            raise ValueError(f"Unexpected automated region volumes for {session}")
        identity = f"lumiere:v202211:{subject}:{session}"
        rows.append({
            "analysis_id": str(uuid5(NAMESPACE_URL, "analysis:" + identity)),
            "exam_ref": str(uuid5(NAMESPACE_URL, "exam:" + identity)),
            "patient_ref": DEMO_PATIENT,
            "date": (ORIGIN + timedelta(weeks=week)).isoformat(),
            "volume_cm3": sum(volumes.values()) / 1000,
            "segmentation_model_version": MODEL,
        })
    return rows


def publish(rows):
    settings = Path(".env")
    env = dict(entry.split("=", 1) for entry in settings.read_text(encoding="utf-8-sig").splitlines()
               if "=" in entry and not entry.startswith("#")) if settings.is_file() else {}
    login = "http://localhost:8180/realms/brained/protocol/openid-connect/token"
    secret = os.getenv("WORKER_CLIENT_SECRET") or env["WORKER_CLIENT_SECRET"]
    response = httpx.post(login, data={"grant_type": "client_credentials", "client_id": "analysis-worker",
                                      "client_secret": secret}, timeout=10, trust_env=False)
    response.raise_for_status()
    forward = """
import json, sys
from urllib.request import Request, urlopen
payload = json.load(sys.stdin)
for row in payload["rows"]:
    request = Request("http://dashboard:8080/internal/measurements", data=json.dumps(row).encode(),
                      headers={"Authorization": "Bearer " + payload["token"], "Content-Type": "application/json"})
    with urlopen(request, timeout=10) as reply:
        assert reply.status == 204
"""
    subprocess.run(["docker", "compose", "exec", "-T", "segmentation", "python", "-c", forward],
                   input=json.dumps({"token": response.json()["access_token"], "rows": rows}),
                   text=True, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subject", default="Patient-001")
    parser.add_argument("--visits", type=int, default=3)
    parser.add_argument("--archive", type=Path, help="Use a previously downloaded publisher ZIP")
    parser.add_argument("--publish", action="store_true", help="Import into the dedicated demo patient")
    args = parser.parse_args()
    if not 2 <= args.visits <= 5 or not re.fullmatch(r"Patient-\d{3}", args.subject):
        parser.error("Select an anonymized Patient-NNN and two to five distinct visits.")
    reader = ArchiveRanges() if not args.archive else None
    with ZipFile(args.archive or reader) as archive:
        rows = measurements(archive, args.subject, args.visits)
    if args.publish:
        publish(rows)
    print(json.dumps(rows, indent=2))
    if reader:
        print(f"Transferred {reader.bytes_downloaded:,} bytes from the LUMIERE ZIP.")


if __name__ == "__main__":
    main()
