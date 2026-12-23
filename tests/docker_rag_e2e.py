"""Verify Docker Ollama reporting, abstention and outage fallback."""

import csv
import json
import os
from pathlib import Path
import subprocess
from time import perf_counter

import httpx

from tests.phase4_e2e import clients, wait_for
from tests.fixtures import exam_files

COMPOSE = ["docker", "compose", "-f", "docker-compose.yml", "-f", "docker-compose.gpu.yml",
           "--profile", "phase4", "--profile", "gpu", "--profile", "rag"]


def compose(*args, **kwargs):
    return subprocess.run([*COMPOSE, *args], check=True, **kwargs)


def memory_peak():
    result = compose("exec", "-T", "ollama", "sh", "-c",
                     "cat /sys/fs/cgroup/memory.peak", capture_output=True, text=True)
    return int(result.stdout.strip())


def worker_token():
    settings = dict(line.split("=", 1) for line in Path(".env").read_text(encoding="utf-8-sig").splitlines()
                    if "=" in line and not line.startswith("#"))
    with httpx.Client(trust_env=False) as client:
        response = client.post("http://localhost:8180/realms/brained/protocol/openid-connect/token",
                               data={"grant_type": "client_credentials", "client_id": "analysis-worker",
                                     "client_secret": os.getenv("WORKER_CLIENT_SECRET") or settings["WORKER_CLIENT_SECRET"]})
        response.raise_for_status()
        return response.json()["access_token"]


def main():
    gateway, actors = clients()
    doctor, owner = actors["doctor-a"], actors["patient-a"]
    rows = []
    with gateway:
        exam = "671a9152-89f8-4dc4-8e1e-ee2d42099588"
        record = gateway.get(f"exams/{exam}", headers=doctor)
        record.raise_for_status()
        patient = record.json()["patient_ref"]
        gateway.post("exams", headers=doctor, files=exam_files(),
                     data={"patient_ref": patient, "exam_date": "2025-01-01"}).raise_for_status()
        submitted = gateway.post("analyses", headers=doctor, json={"exam_id": exam})
        submitted.raise_for_status()
        analysis = f"analyses/{submitted.json()['id']}"
        report = analysis + "/report"
        wait_for(gateway, doctor, analysis, lambda row: row["processing_status"] == "COMPLETED", seconds=120)
        gateway.post(analysis + "/review", headers=doctor, json={"decision": "APPROVED"}).raise_for_status()
        baseline = gateway.get(report, headers=doctor).json()["deterministic_content"]
        start = perf_counter()
        generated = gateway.post(report + "/narrative", headers=doctor, timeout=50)
        generated.raise_for_status()
        draft = generated.json()
        assert draft["deterministic_content"] == baseline
        assert len(draft["sources"]) == 1 and "[1]" in draft["narrative"] and draft["sources"][0]["translation"]
        rows.append(("cited_narrative", perf_counter() - start, memory_peak(), "passed"))
        assert gateway.get(report, headers=owner).status_code == 404
        gateway.post(report, headers=doctor, json={"narrative_revision": draft["narrative_revision"]}).raise_for_status()
        published = gateway.get(report, headers=owner).json()
        assert published["deterministic_content"] == baseline and published["sources"] == draft["sources"]

        start = perf_counter()
        result = compose("exec", "-T", "rag", "python", "-c", """
import json, sys
from urllib.request import Request, urlopen
token = sys.stdin.read().strip()
req = Request('http://127.0.0.1:8103/api/v1/narratives',
              data=json.dumps({'question': 'Quel traitement dois-je prendre ?'}).encode(),
              headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
result = json.load(urlopen(req, timeout=15))
assert result['sources'] == [] and 'Aucune référence pertinente' in result['narrative']
""", input=worker_token(), text=True, capture_output=True)
        assert result.returncode == 0
        rows.append(("abstention", perf_counter() - start, memory_peak(), "passed"))
        fallback = gateway.post("analyses", headers=doctor, json={"exam_id": exam})
        fallback.raise_for_status()
        analysis = f"analyses/{fallback.json()['id']}"
        report = analysis + "/report"
        wait_for(gateway, doctor, analysis, lambda row: row["processing_status"] == "COMPLETED", seconds=120)
        gateway.post(analysis + "/review", headers=doctor, json={"decision": "APPROVED"}).raise_for_status()
        baseline = gateway.get(report, headers=doctor).json()["deterministic_content"]
        peak = memory_peak()
        compose("stop", "ollama")
        try:
            start = perf_counter()
            generated = gateway.post(report + "/narrative", headers=doctor, timeout=50)
            generated.raise_for_status()
            assert generated.json()["narrative"] is None
            assert generated.json()["deterministic_content"] == baseline
            gateway.post(report, headers=doctor, json={}).raise_for_status()
            published = gateway.get(report, headers=owner).json()
            assert published["deterministic_content"] == baseline and published["narrative"] is None
            rows.append(("ollama_stopped_fallback", perf_counter() - start, peak, "passed"))
        finally:
            compose("start", "ollama")
    output = Path("docs/evidence/block-i-rag.csv")
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("operation", "latency_seconds", "ollama_cgroup_peak_bytes", "outcome"))
        writer.writerows(rows)
    print("Docker RAG citation, abstention and stopped-Ollama deterministic fallback passed.")


if __name__ == "__main__":
    main()
