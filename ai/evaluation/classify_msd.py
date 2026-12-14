"""Measure the Cheng classifier's slice-selection behavior on the fixed MSD glioma set."""

import argparse
from collections import Counter
import csv
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import nibabel as nib

from ai.brats import load_sequences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/Task01_BrainTumour"))
    parser.add_argument("--url", default="http://127.0.0.1:8102/api/v1/classifications")
    parser.add_argument("--output", type=Path, default=Path("docs/evidence/phase-7b/msd-classifier.csv"))
    args = parser.parse_args()
    config = Path(".env")
    env = dict(line.split("=", 1) for line in config.read_text(encoding="utf-8-sig").splitlines()
               if "=" in line and not line.startswith("#")) if config.is_file() else {}
    secret = os.getenv("WORKER_CLIENT_SECRET") or env["WORKER_CLIENT_SECRET"]
    issuer = os.getenv("OIDC_ISSUER", "http://localhost:8180/realms/brained")
    metadata = json.loads((args.data / "dataset.json").read_text(encoding="utf-8"))
    holdout = Path(__file__).with_name("msd_task01_holdout.txt").read_text().split()
    assert len(holdout) == len(set(holdout)) == 48
    rows = []
    with httpx.Client(timeout=30, trust_env=False) as client, TemporaryDirectory() as temp:
        token = client.post(f"{issuer}/protocol/openid-connect/token", data={
            "grant_type": "client_credentials", "client_id": "analysis-worker", "client_secret": secret,
        })
        token.raise_for_status()
        headers = {"Authorization": f"Bearer {token.json()['access_token']}"}
        for case in holdout:
            _, sequences = load_sequences(nib.load(args.data / "imagesTr" / f"{case}.nii.gz"), metadata)
            sequence = Path(temp) / "T1CE.nii.gz"
            nib.save(sequences["T1CE"], sequence)
            with sequence.open("rb") as stream:
                response = client.post(args.url, headers=headers, files={"T1CE": (sequence.name, stream)})
            response.raise_for_status()
            result = response.json()
            rows.append((case, "glioma", result["tumor_type"], result["score"], result["version"],
                         result["preprocessing_version"], result["weights_sha256"]))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        output = csv.writer(stream, lineterminator="\n")
        output.writerow(("case", "reference", "prediction", "score", "version", "preprocessing", "weights_sha256"))
        output.writerows(rows)
    counts = Counter(row[2] for row in rows)
    print(f"Glioma recall on MSD: {counts['glioma']}/{len(rows)}; predicted classes: {dict(counts)}")


if __name__ == "__main__":
    main()
