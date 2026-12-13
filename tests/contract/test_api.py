import hashlib
import os
import struct
import time
import unittest
from datetime import date, datetime, timedelta
from uuid import uuid4

import httpx

from tests.fixtures import SEQUENCES, exam_files


class ApiContractTests(unittest.TestCase):
    def setUp(self):
        base_url = os.environ.get("API_BASE_URL")
        if not base_url:
            self.skipTest("Set API_BASE_URL to run the HTTP contract tests.")
        token = os.environ.get("API_BEARER_TOKEN")
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self.client = httpx.Client(base_url=base_url, headers=headers, timeout=10.0, trust_env=False)
        self.addCleanup(self.client.close)
        self.patient_ref = os.environ.get("API_PATIENT_REF", str(uuid4()))
        self.poll_timeout = float(os.environ.get("API_POLL_TIMEOUT", "30"))

    def success(self, response, status: int) -> dict:
        self.assertEqual(response.status_code, status, response.text)
        body = response.json()
        if "mock" in body:
            self.assertIs(body["mock"], True)
        return body

    def error(self, response, status: int, code: str) -> dict:
        body = self.success(response, status)
        self.assertEqual(body["error"], code)
        self.assertTrue(body["message"])
        self.assertIsInstance(body["details"], dict)
        return body["details"]

    def upload(self, exam_date="2025-01-10", files=None):
        return self.client.post(
            "exams",
            data={"patient_ref": self.patient_ref, "exam_date": exam_date},
            files=exam_files() if files is None else files,
        )

    def create_analysis(self, exam_id: str) -> dict:
        analysis = self.success(self.client.post("analyses", json={"exam_id": exam_id}), 202)
        self.assertEqual(analysis["exam_ref"], exam_id)
        self.assertEqual(analysis["processing_status"], "QUEUED")
        self.assertEqual(analysis["review_status"], "PENDING")
        self.assertEqual(analysis["attempt_count"], 1)
        self.assertIsNone(analysis.get("result"))
        self.assertIsNone(analysis.get("error_code"))
        return analysis

    def wait_for_completion(self, analysis_id: str) -> dict:
        deadline = time.monotonic() + self.poll_timeout
        while time.monotonic() < deadline:
            analysis = self.success(self.client.get(f"analyses/{analysis_id}"), 200)
            status = analysis["processing_status"]
            if status == "COMPLETED":
                self.assertEqual(analysis["review_status"], "PENDING")
                self.assertIsNone(analysis.get("error_code"))
                created, started, completed = [
                    datetime.fromisoformat(analysis[field])
                    for field in ("created_at", "started_at", "completed_at")
                ]
                self.assertLessEqual(created, started)
                self.assertLessEqual(started, completed)
                return analysis
            self.assertIn(status, {"QUEUED", "PROCESSING"}, analysis)
            self.assertIsNone(analysis.get("result"))
            time.sleep(0.1)
        self.fail(f"Analysis {analysis_id} exceeded the polling timeout.")

    def test_health(self):
        body = self.success(self.client.get("health"), 200)
        self.assertEqual(body["status"], "ok")

    def test_upload_and_read_exam(self):
        files = exam_files()
        exam = self.success(self.upload(files=files), 201)
        self.assertEqual(exam["patient_ref"], self.patient_ref)
        self.assertEqual(exam["exam_date"], "2025-01-10")
        self.assertEqual(len(exam["sequences"]), len(SEQUENCES))
        self.assertEqual({item["sequence_type"] for item in exam["sequences"]}, set(SEQUENCES))
        for sequence in exam["sequences"]:
            self.assertEqual(sequence["exam_id"], exam["id"])
            checksum = hashlib.sha256(files[sequence["sequence_type"]][1]).hexdigest()
            self.assertEqual(sequence["sha256"], checksum)
            self.assertTrue(sequence["storage_key"])
            self.assertEqual(sequence["dimensions"], [2, 2, 2])
            self.assertEqual(sequence["voxel_spacing"], [1.0, 1.0, 1.0])
            self.assertEqual(sequence["affine"], [[1,0,0,0], [0,1,0,0], [0,0,1,0], [0,0,0,1]])
        self.assertEqual(self.success(self.client.get(f"exams/{exam['id']}"), 200), exam)

    def test_unsupported_files(self):
        for filename in ("scan.dcm", "scan.nii", "scan.nii.gz"):
            with self.subTest(filename=filename):
                files = exam_files()
                files["T2"] = (filename, b"Invalid imaging file")
                self.error(self.upload(files=files), 415, "UNSUPPORTED_FORMAT")

    def test_missing_sequence(self):
        files = exam_files()
        del files["FLAIR"]
        details = self.error(self.upload(files=files), 422, "MISSING_SEQUENCE")
        self.assertIn("FLAIR", details["sequences"])

    def test_geometry_mismatch(self):
        files = exam_files()
        filename, raw = files["T2"]
        shifted = bytearray(raw)
        struct.pack_into("<f", shifted, 292, 9.0)
        files["T2"] = (filename, bytes(shifted))
        self.error(self.upload(files=files), 422, "GEOMETRY_MISMATCH")

    def test_duplicate_pending_analysis(self):
        exam = self.success(self.upload(), 201)
        self.create_analysis(exam["id"])
        self.error(self.client.post("analyses", json={"exam_id": exam["id"]}), 409, "ANALYSIS_ACTIVE")

    def test_dev_contract_scenarios(self):
        if os.environ.get("API_TEST_CONTROLS") != "1":
            self.skipTest("Development fault-injection controls are not configured.")
        exam = self.success(self.upload(), 201)
        self.error(self.client.get(f"exams/{exam['id']}", headers={"X-Mock-Forbid": "true"}), 403, "FORBIDDEN")
        job = self.success(self.client.post(
            "analyses", json={"exam_id": exam["id"]}, headers={"X-Mock-Restart": "true"}
        ), 202)
        route = f"analyses/{job['id']}"
        deadline = time.monotonic() + self.poll_timeout
        while time.monotonic() < deadline:
            failed = self.success(self.client.get(route), 200)
            if failed["processing_status"] == "FAILED":
                break
            time.sleep(0.1)
        else:
            self.fail("Simulated restart did not fail the job.")
        self.assertEqual(failed["error_code"], "WORKER_RESTART")
        self.assertEqual(self.success(self.client.post(f"{route}/retry"), 202)["attempt_count"], 2)
        self.wait_for_completion(job["id"])
        second = self.success(self.upload("2025-02-10"), 201)
        changed = self.success(self.client.post(
            "analyses", json={"exam_id": second["id"]}, headers={"X-Mock-Model-Version": "mock-2"}
        ), 202)
        self.wait_for_completion(changed["id"])
        evolution = self.success(self.client.get(f"patients/{self.patient_ref}/evolution"), 200)
        self.assertIs(evolution["mixed_model_versions"], True)

    def test_unknown_resources(self):
        missing = str(uuid4())
        for route in (f"exams/{missing}", f"analyses/{missing}", f"patients/{missing}/evolution"):
            with self.subTest(route=route):
                self.error(self.client.get(route), 404, "NOT_FOUND")
        self.error(self.client.post("analyses", json={"exam_id": missing}), 404, "NOT_FOUND")

    def test_invalid_analysis_request(self):
        self.error(self.client.post("analyses", json={}), 422, "INVALID_REQUEST")

    def test_analysis_review_and_evolution(self):
        expected_measurements = []
        first_date = date(1900, 1, 1) + timedelta(days=uuid4().int % 45000)
        second_date = first_date + timedelta(days=30)
        for exam_date, decision in ((second_date.isoformat(), "APPROVED"), (first_date.isoformat(), "REJECTED")):
            exam = self.success(self.upload(exam_date), 201)
            analysis = self.create_analysis(exam["id"])
            route = f"analyses/{analysis['id']}"
            completed = self.wait_for_completion(analysis["id"])
            result = completed["result"]
            self.assertGreaterEqual(result["volume_cm3"], 0)
            self.assertGreaterEqual(result["max_diameter_mm"], 0)
            self.assertIsInstance(result["region_volumes_cm3"], dict)
            self.assertIsInstance(result["distances_mm"], list)
            distances = result["distances_mm"]
            self.assertEqual(len(distances), 3)
            self.assertEqual(
                {(entry["structure"], entry["region"]) for entry in distances},
                {("brain_surface", name) for name in ("whole_tumor", "tumor_core", "enhancing_tumor")},
            )
            for entry in distances:
                self.assertEqual(set(entry), {"structure", "region", "distance_mm"})
                if entry["distance_mm"] is not None:
                    self.assertGreaterEqual(entry["distance_mm"], 0)
            classification = result["classification"]
            self.assertIn(classification["status"], {"AVAILABLE", "FAILED", "NOT_RUN"})
            if classification["status"] == "AVAILABLE":
                self.assertTrue(classification["tumor_type"])
                self.assertIsInstance(classification["score"], (float, int))
            model_version = result["model_info"]["segmentation_version"]
            self.assertEqual(completed["segmentation_model_version"], model_version)
            self.assertEqual(completed["preprocessing_version"], result["model_info"]["preprocessing_version"])
            self.error(self.client.post(f"{route}/retry"), 409, "INVALID_STATE")

            reviewed = self.success(self.client.post(f"{route}/review", json={"decision": decision}), 200)
            self.assertEqual(reviewed["processing_status"], "COMPLETED")
            self.assertEqual(reviewed["review_status"], decision)
            self.assertEqual(reviewed["result"], result)
            self.assertEqual(self.success(self.client.get(route), 200)["review_status"], decision)
            self.error(self.client.post(f"{route}/review", json={"decision": decision}), 409, "INVALID_STATE")
            expected_measurements.append((exam_date, result["volume_cm3"], model_version))

        deadline = time.monotonic() + self.poll_timeout
        while time.monotonic() < deadline:
            evolution = self.success(self.client.get(f"patients/{self.patient_ref}/evolution"), 200)
            measurements = [
                (item["date"], item["volume_cm3"], item["segmentation_model_version"])
                for item in evolution["measurements"]
            ]
            if all(expected in measurements for expected in expected_measurements):
                break
            time.sleep(0.1)
        else:
            self.fail(f"Evolution did not publish the expected completed measurements: {expected_measurements}")
        dates = [item[0] for item in measurements]
        self.assertEqual(dates, sorted(dates))
        self.assertIs(evolution["mixed_model_versions"], len({item[2] for item in measurements}) > 1)
