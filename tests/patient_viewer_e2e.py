"""Verify publication and patient ownership on both private MRI delivery routes."""

from tests.fixtures import exam_files
from tests.phase4_e2e import clients, wait_for


def main():
    gateway, actors = clients()
    doctor = actors["doctor-a"]
    with gateway:
        exam = gateway.post("exams", headers=doctor, files=exam_files(),
                            data={"patient_ref": "patient-demo-a", "exam_date": "2025-04-05"})
        exam.raise_for_status()
        exam_id = exam.json()["id"]
        response = gateway.post("analyses", headers=doctor, json={"exam_id": exam_id})
        response.raise_for_status()
        analysis_id = response.json()["id"]
        analysis = f"analyses/{analysis_id}"
        wait_for(gateway, doctor, analysis, lambda body: body["processing_status"] == "COMPLETED")
        flair = f"exams/{exam_id}/flair.nii.gz?analysis_id={analysis_id}"
        mask = f"{analysis}/mask.nii.gz"
        for path in (flair, mask):
            assert gateway.get(path, headers=doctor).status_code == 200
            assert gateway.get(path, headers=actors["patient-a"]).status_code == 404

        gateway.post(f"{analysis}/review", headers=doctor, json={"decision": "APPROVED"}).raise_for_status()
        gateway.post(f"{analysis}/report", headers=doctor).raise_for_status()
        for path in (flair, mask):
            received = gateway.get(path, headers=actors["patient-a"])
            assert received.status_code == 200
            assert received.content.startswith(b"\x1f\x8b")
            assert gateway.get(path, headers=actors["patient-b"]).status_code == 403
            assert gateway.get(path, headers=actors["admin"]).status_code == 403

        missing = gateway.get(f"exams/{exam_id}/flair.nii.gz", headers=actors["patient-a"])
        assert missing.status_code == 403
        wrong_exam = gateway.post("exams", headers=doctor, files=exam_files(),
                                  data={"patient_ref": "patient-demo-a", "exam_date": "2025-04-06"})
        wrong_exam.raise_for_status()
        wrong_url = f"exams/{wrong_exam.json()['id']}/flair.nii.gz?analysis_id={analysis_id}"
        assert gateway.get(wrong_url, headers=actors["patient-a"]).status_code == 403
    print("Published MRI and mask ownership checks passed.")


if __name__ == "__main__":
    main()
