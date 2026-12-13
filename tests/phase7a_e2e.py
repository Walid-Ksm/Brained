"""Verify the deterministic report lifecycle using a synthetic NIfTI exam."""

from tests.fixtures import exam_files
from tests.phase4_e2e import clients, wait_for


def main():
    gateway, actors = clients()
    doctor = actors["doctor-a"]
    patient = actors["patient-a"]
    with gateway:
        exam = gateway.post("exams", headers=doctor, files=exam_files(),
                            data={"patient_ref": "patient-demo-a", "exam_date": "2025-04-03"})
        assert exam.status_code == 201, exam.text
        queued = gateway.post("analyses", headers=doctor, json={"exam_id": exam.json()["id"]})
        assert queued.status_code == 202, queued.text
        analysis_id = queued.json()["id"]
        analysis_path = f"analyses/{analysis_id}"
        report_path = f"{analysis_path}/report"
        listing = "analyses/reports?patient_ref=patient-demo-a"
        analysis = wait_for(gateway, doctor, analysis_path,
                            lambda body: body["processing_status"] in {"COMPLETED", "FAILED"})
        assert analysis["processing_status"] == "COMPLETED", analysis["error_code"]

        draft = gateway.get(report_path, headers=doctor)
        assert draft.status_code == 200, draft.text
        content = draft.json()["deterministic_content"]
        assert draft.json()["status"] == "DRAFT" and content["review_status"] == "PENDING"
        assert content["volume_cm3"] == analysis["result"]["volume_cm3"]
        assert content["max_diameter_mm"] == analysis["result"]["max_diameter_mm"]
        assert content["distances_mm"] == analysis["result"]["distances_mm"]
        assert content["exam_date"] == "2025-04-03" and content["exam_ref"] == exam.json()["id"]
        assert draft.json()["narrative"] is None and draft.json()["sources"] == []
        assert gateway.get(report_path, headers=patient).status_code == 404
        assert gateway.get(report_path, headers=actors["doctor-b"]).status_code == 403
        assert gateway.post(report_path, headers=doctor).status_code == 409
        assert gateway.post(report_path, headers=patient).status_code == 403
        assert all(item["analysis_id"] != analysis_id for item in gateway.get(listing, headers=patient).json())

        review = gateway.post(f"{analysis_path}/review", headers=doctor, json={"decision": "APPROVED"})
        assert review.status_code == 200, review.text
        published = gateway.post(report_path, headers=doctor)
        assert published.status_code == 200, published.text
        report = published.json()
        assert report["status"] == "PUBLISHED" and report["id"] == draft.json()["id"]
        assert report["deterministic_content"] == {**content, "review_status": "APPROVED"}
        assert gateway.post(report_path, headers=doctor).json() == report
        assert gateway.get(report_path, headers=patient).json() == report
        assert report in gateway.get(listing, headers=patient).json()
        assert gateway.get(report_path, headers=actors["patient-b"]).status_code == 403
        assert gateway.get(listing, headers=actors["patient-b"]).status_code == 403
        assert gateway.get(listing, headers=actors["admin"]).status_code == 403

        events = gateway.get("audit", headers=actors["admin"]).json()
        matches = [row for row in events if row["resource_id"] == analysis_id and row["action"] == "REPORT_PUBLISHED"]
        assert len(matches) == 1 and matches[0]["correlation_id"] == published.headers["X-Correlation-ID"]
    print("Report draft, approval, idempotent publication, snapshot, ownership and audit passed.")


if __name__ == "__main__":
    main()
