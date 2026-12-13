"""Verify the Phase 4 Compose stack using only local demo identities."""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

import httpx


def credentials():
    values = {}
    env = Path(".env")
    if env.is_file():
        values.update(line.split("=", 1) for line in env.read_text(encoding="utf-8-sig").splitlines()
                      if line and not line.startswith("#") and "=" in line)
    return os.getenv("DEMO_PASSWORD") or values["DEMO_PASSWORD"]


def clients():
    login = httpx.Client(base_url="http://localhost:8180/realms/brained/protocol/openid-connect/", trust_env=False)
    gateway = httpx.Client(base_url="http://127.0.0.1:8080/api/v1/", timeout=45, trust_env=False)
    actors = {}
    for username in ("doctor-a", "doctor-b", "patient-a", "patient-b", "admin"):
        response = login.post("token", data={"grant_type": "password", "client_id": "brained-local",
                              "username": username, "password": credentials()})
        response.raise_for_status()
        actors[username] = {"Authorization": f"Bearer {response.json()['access_token']}"}
    login.close()
    return gateway, actors


def roles(gateway, actors):
    rows = []
    checks = [
        ("doctor-a", "patients/patient-demo-a", 200),
        ("doctor-a", "patients/patient-demo-b", 403),
        ("doctor-b", "patients/patient-demo-a", 403),
        ("patient-a", "patients/patient-demo-a", 200),
        ("patient-a", "patients/patient-demo-b", 403),
        ("patient-a", "patients/patient-demo-a/evolution", 200),
        ("patient-a", "patients/patient-demo-b/evolution", 403),
        ("admin", "patients/patient-demo-a", 403),
        ("admin", "patients/patient-demo-a/evolution", 403),
        ("admin", "audit", 200),
        ("doctor-a", "audit", 403),
        ("anonymous", "patients/patient-demo-a", 401),
    ]
    for actor, path, expected in checks:
        response = gateway.get(path, headers=actors.get(actor, {}))
        assert response.status_code == expected, (actor, path, response.status_code, response.text[:250])
        if expected == 403:
            assert response.json()["error"] == "FORBIDDEN"
        rows.append((actor, f"GET /api/v1/{path}", expected, response.status_code))
    return rows


def wait_for(gateway, headers, path, condition, seconds=180):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            result = gateway.get(path, headers=headers)
            if result.status_code == 200 and condition(result.json()):
                return result.json()
        except httpx.TransportError:
            pass
        time.sleep(1)
    raise AssertionError(f"Expected state did not arrive from {path}")


def recover(gateway, actors):
    job = str(uuid4())
    correlation = str(uuid4())
    fixture = f"""
        insert into analysis(id,exam_ref,patient_ref,exam_date,owner_ref,processing_status,started_at,sequences,correlation_id)
        values('{job}','restart-fixture','patient-demo-a','2025-01-01','00000000-0000-4000-8000-000000000011',
               'PROCESSING',now()-interval '1 hour','[]','{correlation}');
    """
    subprocess.run(["docker", "compose", "exec", "-T", "analysis-db", "psql",
                    "-U", "analysis", "-d", "analysis", "-v", "ON_ERROR_STOP=1", "-c", fixture], check=True)
    subprocess.run(["docker", "compose", "restart", "analysis"], check=True)
    path = f"analyses/{job}"
    recovered = wait_for(gateway, actors["doctor-a"], path,
                         lambda body: body["processing_status"] == "FAILED", seconds=90)
    assert recovered["error_code"] == "WORKER_RESTART" and recovered["attempt_count"] == 1
    response = gateway.post(f"{path}/retry", headers=actors["doctor-a"])
    assert response.status_code == 202, response.text
    assert response.json()["processing_status"] == "QUEUED" and response.json()["attempt_count"] == 2
    audit = gateway.get("audit", headers=actors["admin"]).json()
    assert any(row["resource_id"] == job and row["outcome"] == "WORKER_RESTART"
               and row["correlation_id"] == correlation for row in audit)
    return ("Stale PostgreSQL job recovered as FAILED / WORKER_RESTART on analysis-service restart. "
            "Authorized retry returned QUEUED with attempt_count=2. Audit retained the supplied correlation ID.")


def end_to_end(gateway, actors):
    import nibabel as nib
    from ai.brats import load_sequences

    source = Path("data/Task01_BrainTumour")
    metadata = json.loads((source / "dataset.json").read_text())
    _, images = load_sequences(nib.load(source / "imagesTr/BRATS_457.nii.gz"), metadata)
    doctor = actors["doctor-a"]
    with TemporaryDirectory() as temporary:
        files = {}
        for name, image in images.items():
            path = Path(temporary) / f"{name}.nii.gz"
            nib.save(image, path)
            files[name] = (path.name, path.read_bytes())
        response = gateway.post("exams", headers=doctor, files=files,
                                data={"patient_ref": "patient-demo-a", "exam_date": "2025-01-10"})
    assert response.status_code == 201, response.text
    exam = response.json()
    response = gateway.post("analyses", headers=doctor, json={"exam_id": exam["id"]})
    assert response.status_code == 202, response.text
    cid = response.headers["X-Correlation-ID"]
    path = f"analyses/{response.json()['id']}"
    analysis = wait_for(gateway, doctor, path, lambda body: body["processing_status"] in {"COMPLETED", "FAILED"})
    assert analysis["processing_status"] == "COMPLETED", analysis
    assert analysis["result"]["mask_key"] and len(analysis["result"]["distances_mm"]) == 3
    assert analysis["result"]["volume_cm3"] >= 0
    other = gateway.get(path, headers=actors["patient-b"])
    assert other.status_code == 403 and other.json()["error"] == "FORBIDDEN"
    reviewed = gateway.post(f"{path}/review", headers=doctor, json={"decision": "APPROVED"})
    assert reviewed.status_code == 200 and reviewed.json()["review_status"] == "APPROVED"
    wait_for(gateway, doctor, "patients/patient-demo-a/evolution",
             lambda body: bool(body["measurements"]))
    audit = gateway.get("audit", headers=actors["admin"]).json()
    assert any(row["resource_id"] == analysis["id"] and row["action"] == "ANALYSIS_COMPLETED"
               and row["correlation_id"] == cid for row in audit)
    print(f"End-to-end verified, audit correlation {cid}.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["roles", "recovery", "full"])
    args = parser.parse_args()
    evidence = Path("docs/evidence")
    gateway, actors = clients()
    with gateway:
        if args.mode == "roles":
            rows = roles(gateway, actors)
            with (evidence / "phase-4-role-matrix.csv").open("w", newline="", encoding="utf-8") as output:
                csv.writer(output).writerows([("actor", "endpoint", "expected", "actual"), *rows])
            print(f"{len(rows)} role checks passed.")
        elif args.mode == "recovery":
            result = recover(gateway, actors)
            (evidence / "phase-4-job-recovery.log").write_text(result + "\n", encoding="utf-8")
            print(result)
        else:
            end_to_end(gateway, actors)


if __name__ == "__main__":
    main()
