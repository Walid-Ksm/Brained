"""Exercise narrative review, access, and deterministic fallback on local Compose."""

import os

from tests.fixtures import exam_files
from tests.phase4_e2e import clients, wait_for


def main():
    expect_narrative = os.getenv("EXPECT_RAG") == "1"
    gateway, actors = clients()
    doctor, owner = actors["doctor-a"], actors["patient-a"]
    with gateway:
        exam = gateway.post("exams", headers=doctor, files=exam_files(),
                            data={"patient_ref": "patient-demo-a", "exam_date": "2025-04-04"})
        exam.raise_for_status()
        if expect_narrative:
            gateway.post("exams", headers=doctor, files=exam_files(),
                         data={"patient_ref": "patient-demo-a", "exam_date": "2025-04-05"}).raise_for_status()
        queued = gateway.post("analyses", headers=doctor, json={"exam_id": exam.json()["id"]})
        queued.raise_for_status()
        analysis_id = queued.json()["id"]
        analysis = f"analyses/{analysis_id}"
        report = f"{analysis}/report"
        wait_for(gateway, doctor, analysis, lambda body: body["processing_status"] == "COMPLETED")
        assert gateway.post(report + "/narrative", headers=owner).status_code == 403
        assert gateway.post(report + "/narrative", headers=actors["doctor-b"]).status_code == 403
        assert gateway.post(f"{analysis}/review", headers=doctor, json={"decision": "APPROVED"}).status_code == 200
        baseline = gateway.get(report, headers=doctor).json()["deterministic_content"]
        proposed = gateway.post(report + "/narrative", headers=doctor, timeout=50)
        proposed.raise_for_status()
        draft = proposed.json()
        assert draft["deterministic_content"] == baseline
        if expect_narrative:
            assert draft["narrative"] and len(draft["sources"]) == 1
            assert "[1]" in draft["narrative"] and draft["sources"][0]["translation"]
            assert gateway.post(report, headers=doctor, json={"narrative_revision": "wrong"}).status_code == 409
            selection = {"narrative_revision": draft["narrative_revision"]}
        else:
            assert draft["narrative"] is None
            selection = {}
        assert gateway.get(report, headers=owner).status_code == 404
        result = gateway.post(report, headers=doctor, json=selection)
        result.raise_for_status()
        published = gateway.get(report, headers=owner).json()
        assert published["deterministic_content"] == baseline
        assert published["narrative"] == draft["narrative"] and published["sources"] == draft["sources"]
        preview_route = "analyses/reports/narrative-preview?patient_ref=patient-demo-a"
        assert gateway.post(preview_route, headers=owner, json={"topic": "VOLUME"}).status_code == 403
        assert gateway.post(preview_route, headers=actors["doctor-b"], json={"topic": "VOLUME"}).status_code == 403
        preview = gateway.post(preview_route, headers=doctor, json={"topic": "VOLUME"}, timeout=50)
        preview.raise_for_status()
        if expect_narrative:
            assert preview.json()["sources"][0]["chunk_id"] == "volume"
        assert gateway.get(report, headers=owner).json() == published
    print("Narrative review and publication passed." if expect_narrative else "Deterministic fallback passed.")


if __name__ == "__main__":
    main()
