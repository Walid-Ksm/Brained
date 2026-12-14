"""Direct service authorization and recovery from a real segmentation outage."""

import json
import subprocess
import sys

from tests.fixtures import exam_files
from tests.phase4_e2e import clients, wait_for


def compose(*args, **kwargs):
    return subprocess.run(["docker", "compose", "--profile", "phase4", *args], check=True, **kwargs)


def verify_direct(actors, exam, analysis):
    checks = [
        ("gateway", "patients/patient-demo-a", "anonymous", 401),
        ("gateway", "patients/patient-demo-a", "patient-b", 403),
        ("patient", "patients/patient-demo-a", "doctor-a", 200),
        ("patient", "patients/patient-demo-a", "doctor-b", 403),
        ("imaging", f"exams/{exam}", "patient-a", 200),
        ("imaging", f"exams/{exam}", "patient-b", 403),
        ("analysis", f"analyses/{analysis}", "doctor-a", 200),
        ("analysis", f"analyses/{analysis}", "admin", 403),
        ("analysis", f"analyses/{analysis}", "patient-b", 403),
        ("dashboard", "patients/patient-demo-a/evolution", "doctor-a", 200),
        ("dashboard", "patients/patient-demo-a/evolution", "patient-b", 403),
    ]
    script = """
import json, sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
actors, checks = json.load(sys.stdin)
for service, path, actor, expected in checks:
    request = Request(f"http://{service}:8080/api/v1/{path}", headers=actors.get(actor, {}))
    try:
        with urlopen(request, timeout=15) as response:
            actual = response.status
    except HTTPError as error:
        actual = error.code
    assert actual == expected, (service, actor, path, expected, actual)
print(f"{len(checks)} direct Spring authorization checks passed.")
"""
    compose("exec", "-T", "segmentation", "python", "-c", script,
            input=json.dumps((actors, checks)), text=True)


def main():
    gateway, actors = clients()
    doctor = actors["doctor-a"]
    with gateway:
        exam = gateway.post("exams", headers=doctor, files=exam_files(),
                            data={"patient_ref": "patient-demo-a", "exam_date": "2025-04-10"})
        exam.raise_for_status()
        exam_id = exam.json()["id"]
        stopped = "--demo-only" not in sys.argv
        if stopped:
            compose("stop", "segmentation")
        try:
            submission = gateway.post("analyses", headers=doctor, json={"exam_id": exam_id})
            submission.raise_for_status()
            analysis_id = submission.json()["id"]
            path = f"analyses/{analysis_id}"
            if stopped:
                failure = wait_for(gateway, doctor, path, lambda body: body["processing_status"] == "FAILED")
                assert failure["error_code"], failure
        finally:
            if stopped:
                compose("up", "-d", "--wait", "--no-build", "segmentation")
        if stopped:
            gateway.post(path + "/retry", headers=doctor).raise_for_status()
        complete = wait_for(gateway, doctor, path, lambda body: body["processing_status"] in {"COMPLETED", "FAILED"})
        assert complete["processing_status"] == "COMPLETED", complete
        if stopped:
            assert complete["attempt_count"] == failure["attempt_count"] + 1
        verify_direct(actors, exam_id, analysis_id)
        gateway.post(path + "/review", headers=doctor, json={"decision": "APPROVED"}).raise_for_status()
        gateway.post(path + "/report", headers=doctor).raise_for_status()
    print("Synthetic demo published." if not stopped else "Segmentation outage, FAILED state, retry and publication passed.")


if __name__ == "__main__":
    main()
