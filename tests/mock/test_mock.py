import json
import time
import unittest
from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from mock_api.main import create_app
from mock_api.models import Exam, ProcessingStatus, SubmitReview
from mock_api.state import ApiError, MockState, sample_result
from tests.fixtures import exam_files

PREFIX = "/api/v1"


class MockApiTests(unittest.TestCase):
    def open_client(self, profile: str) -> TestClient:
        self.enterContext(patch.dict("os.environ", {"MOCK_API_PROFILE": profile}))
        return self.enterContext(TestClient(create_app()))

    def create_job(self, client: TestClient) -> str:
        exam = client.post(
            f"{PREFIX}/exams",
            data={"patient_ref": "test-patient", "exam_date": "2025-01-10"},
            files=exam_files(),
        )
        self.assertEqual(exam.status_code, 201, exam.text)
        created = client.post(
            f"{PREFIX}/analyses",
            json={"exam_id": exam.json()["id"]},
            headers={"X-Mock-Fail": "true"},
        )
        self.assertEqual(created.status_code, 202, created.text)
        self.assertIs(created.json()["mock"], True)
        return f"{PREFIX}/analyses/{created.json()['id']}"

    def wait_for_terminal_state(self, client: TestClient, route: str) -> dict:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            response = client.get(route)
            self.assertEqual(response.status_code, 200)
            body = response.json()
            if body["processing_status"] in {"COMPLETED", "FAILED"}:
                return body
            time.sleep(0.05)
        self.fail("The simulated worker did not finish.")

    def test_dev_failure_and_retry(self):
        client = self.open_client("test")
        route = self.create_job(client)
        failed = self.wait_for_terminal_state(client, route)
        self.assertEqual(failed["processing_status"], "FAILED")
        self.assertEqual(failed["error_code"], "MOCK_FAILURE")
        self.assertEqual(failed["review_status"], "PENDING")
        self.assertIsNone(failed["result"])
        self.assertIs(failed["mock"], True)
        self.assertEqual(client.post(f"{route}/review", json={"decision": "APPROVED"}).status_code, 409)

        retry = client.post(f"{route}/retry")
        self.assertEqual(retry.status_code, 202)
        queued = retry.json()
        self.assertEqual(queued["id"], failed["id"])
        self.assertEqual(queued["processing_status"], "QUEUED")
        self.assertEqual(queued["attempt_count"], 2)
        for field in ("started_at", "completed_at", "error_code"):
            self.assertIsNone(queued[field])
        completed = self.wait_for_terminal_state(client, route)
        self.assertEqual(completed["processing_status"], "COMPLETED")
        self.assertEqual(completed["attempt_count"], 2)

    def test_default_profile_ignores_failure_header(self):
        client = self.open_client("")
        completed = self.wait_for_terminal_state(client, self.create_job(client))
        self.assertEqual(completed["processing_status"], "COMPLETED")
        self.assertIsNone(completed["error_code"])

    def test_openapi_export_and_mock_flags(self):
        client = self.open_client("")
        path = Path(__file__).resolve().parents[2] / "docs" / "api" / "mock-api.openapi.json"
        with path.open(encoding="utf-8") as schema:
            self.assertEqual(client.get(f"{PREFIX}/openapi.json").json(), json.load(schema))
        for path in (f"{PREFIX}/health", f"{PREFIX}/exams/missing", f"{PREFIX}/unknown"):
            self.assertIs(client.get(path).json()["mock"], True)


class StateTests(unittest.TestCase):
    def setUp(self):
        self.state = MockState()
        self.add_exam("exam-1", date(2025, 1, 1))

    def add_exam(self, exam_id: str, exam_date: date):
        self.state.exams[exam_id] = Exam(
            id=exam_id,
            patient_ref="test-patient",
            exam_date=exam_date,
            created_at=datetime.now(UTC),
            sequences=[],
        )

    def test_one_active_job_and_review_guard(self):
        analysis = self.state.create_analysis("exam-1", fail=False)
        for status in (ProcessingStatus.QUEUED, ProcessingStatus.PROCESSING):
            analysis.processing_status = status
            with self.assertRaises(ApiError) as duplicate:
                self.state.create_analysis("exam-1", fail=False)
            self.assertEqual(duplicate.exception.code, "ANALYSIS_ACTIVE")
            with self.assertRaises(ApiError) as early_review:
                self.state.review(analysis.id, SubmitReview(decision="APPROVED"))
            self.assertEqual(early_review.exception.code, "INVALID_STATE")
        analysis.processing_status = ProcessingStatus.FAILED
        self.state.create_analysis("exam-1", fail=False)
        with self.assertRaises(ApiError) as blocked_retry:
            self.state.retry(analysis.id)
        self.assertEqual(blocked_retry.exception.code, "ANALYSIS_ACTIVE")
        self.assertEqual(analysis.attempt_count, 1)

    def test_evolution_uses_latest_result_per_exam_and_flags_version_changes(self):
        self.add_exam("exam-2", date(2025, 2, 1))
        self.assertEqual(self.state.evolution("test-patient").measurements, [])
        for exam_id, version in (("exam-2", "v2"), ("exam-1", "old"), ("exam-1", "v1")):
            analysis = self.state.create_analysis(exam_id, fail=False)
            analysis.processing_status = ProcessingStatus.COMPLETED
            analysis.result = sample_result()
            analysis.result.model_info.segmentation_version = version

        evolution = self.state.evolution("test-patient")
        self.assertEqual([item.segmentation_model_version for item in evolution.measurements], ["v1", "v2"])
        self.assertTrue(evolution.mixed_model_versions)
