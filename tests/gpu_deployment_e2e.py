"""Measure one public demo analysis through the real gateway."""

import argparse
import csv
import re
import subprocess
from datetime import datetime
from pathlib import Path

from tests.phase4_e2e import clients, wait_for


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["host", "docker-gpu"])
    parser.add_argument("--exam", default="671a9152-89f8-4dc4-8e1e-ee2d42099588")
    parser.add_argument("--output", type=Path, default=Path("docs/evidence/block-h-gpu.csv"))
    args = parser.parse_args()
    gateway, actors = clients()
    doctor = actors["doctor-a"]
    with gateway:
        exam = gateway.get(f"exams/{args.exam}", headers=doctor)
        exam.raise_for_status()
        response = gateway.post("analyses", headers=doctor, json={"exam_id": args.exam})
        response.raise_for_status()
        analysis = response.json()["id"]
        print(f"Analysis {analysis}", flush=True)
        result = wait_for(gateway, doctor, f"analyses/{analysis}",
                          lambda body: body["processing_status"] in {"COMPLETED", "FAILED"},
                          seconds=90)
        assert result["processing_status"] == "COMPLETED", result
        assert result["result"]["model_info"]["segmentation_model"] == "nnunetv2"
        mask = gateway.get(f"analyses/{analysis}/mask.nii.gz", headers=doctor)
        mask.raise_for_status()
    duration = (datetime.fromisoformat(result["completed_at"]) -
                datetime.fromisoformat(result["created_at"])).total_seconds()
    overlay = "docker-compose.host.yml" if args.mode == "host" else "docker-compose.gpu.yml"
    command = ["docker", "compose", "-f", "docker-compose.yml", "-f", overlay,
               "--profile", "phase4"]
    if args.mode == "docker-gpu":
        command += ["--profile", "gpu"]
    logs = subprocess.check_output([*command, "logs", "--tail", "100", "analysis"], text=True)
    line = next(line for line in reversed(logs.splitlines())
                if f"analysis={analysis}" in line and "outcome=COMPLETED" in line)
    timing = re.search(r"device=(\S+) inference_seconds=(\S+) cuda_peak_allocated_bytes=(\S+)", line)
    assert timing, line
    device, inference_seconds, peak = timing.groups()
    row = {"mode": args.mode, "analysis_id": analysis, "device": device,
           "end_to_end_seconds": duration, "inference_seconds": float(inference_seconds),
           "peak_allocated_vram_mib": float(peak) / (1 << 20) if peak != "null" else "",
           "target_under_60_seconds": duration < 60}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    exists = args.output.exists()
    with args.output.open("a", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row))
        if not exists:
            writer.writeheader()
        writer.writerow(row)
    print(row, flush=True)
    assert device == "cuda", "GPU inference fell back to CPU."


if __name__ == "__main__":
    main()
