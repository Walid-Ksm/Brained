import asyncio
from datetime import UTC, datetime
from uuid import uuid4

from .models import (
    Analysis,
    Classification,
    ClassificationStatus,
    Evolution,
    Exam,
    Measurement,
    ModelInfo,
    ProcessingStatus,
    Result,
    Review,
    SubmitReview,
    StructureDistance,
)

ACTIVE_STATUSES = {ProcessingStatus.QUEUED, ProcessingStatus.PROCESSING}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, **details: object):
        super().__init__(message)
        self.status = status
        self.code = code
        self.details = details


class MockState:
    """In-memory records owned by a single event loop and one worker."""

    def __init__(self):
        self.exams: dict[str, Exam] = {}
        self.analyses: dict[str, Analysis] = {}
        self.reviews: dict[str, Review] = {}
        self.jobs: asyncio.Queue[tuple[str, str | None, str]] = asyncio.Queue()

    def exam(self, exam_id: str) -> Exam:
        exam = self.exams.get(exam_id)
        if exam is None:
            raise ApiError(404, "NOT_FOUND", "Exam not found.")
        return exam

    def analysis(self, analysis_id: str) -> Analysis:
        analysis = self.analyses.get(analysis_id)
        if analysis is None:
            raise ApiError(404, "NOT_FOUND", "Analysis not found.")
        return analysis

    def require_no_active_job(self, exam_id: str) -> None:
        for analysis in self.analyses.values():
            if analysis.exam_ref == exam_id and analysis.processing_status in ACTIVE_STATUSES:
                raise ApiError(409, "ANALYSIS_ACTIVE", "An analysis is already active for this exam.")

    def create_analysis(self, exam_id: str, fail: bool, *, restart: bool = False, version: str = "mock-1") -> Analysis:
        self.exam(exam_id)
        self.require_no_active_job(exam_id)
        analysis = Analysis(id=str(uuid4()), exam_ref=exam_id, created_at=datetime.now(UTC))
        self.analyses[analysis.id] = analysis
        failure = "WORKER_RESTART" if restart else "MOCK_FAILURE" if fail else None
        self.jobs.put_nowait((analysis.id, failure, version))
        return analysis

    def retry(self, analysis_id: str) -> Analysis:
        analysis = self.analysis(analysis_id)
        if analysis.processing_status != ProcessingStatus.FAILED:
            raise ApiError(409, "INVALID_STATE", "Only failed analyses can be retried.")
        self.require_no_active_job(analysis.exam_ref)
        analysis.processing_status = ProcessingStatus.QUEUED
        analysis.started_at = None
        analysis.completed_at = None
        analysis.error_code = None
        analysis.attempt_count += 1
        self.jobs.put_nowait((analysis.id, None, "mock-1"))
        return analysis

    def review(self, analysis_id: str, body: SubmitReview) -> Analysis:
        analysis = self.analysis(analysis_id)
        if analysis.processing_status != ProcessingStatus.COMPLETED or analysis.review_status != "PENDING":
            raise ApiError(409, "INVALID_STATE", "Only completed analyses with a pending review can be reviewed.")
        self.reviews[analysis_id] = Review(
            analysis_id=analysis_id,
            decision=body.decision,
            comment=body.comment,
            doctor_ref="mock-doctor",
            created_at=datetime.now(UTC),
        )
        analysis.review_status = body.decision
        return analysis

    def evolution(self, patient_id: str) -> Evolution:
        exams = {exam.id: exam for exam in self.exams.values() if exam.patient_ref == patient_id}
        if not exams:
            raise ApiError(404, "NOT_FOUND", "Patient not found.")

        latest_by_exam: dict[str, Analysis] = {}
        for analysis in self.analyses.values():
            if analysis.exam_ref in exams and analysis.result is not None:
                previous = latest_by_exam.get(analysis.exam_ref)
                if previous is None or analysis.created_at >= previous.created_at:
                    latest_by_exam[analysis.exam_ref] = analysis

        measurements = [
            Measurement(
                date=exams[exam_id].exam_date,
                volume_cm3=analysis.result.volume_cm3,
                segmentation_model_version=analysis.result.model_info.segmentation_version,
            )
            for exam_id, analysis in latest_by_exam.items()
        ]
        measurements.sort(key=lambda measurement: measurement.date)
        return Evolution(
            measurements=measurements,
            mixed_model_versions=len({item.segmentation_model_version for item in measurements}) > 1,
        )

    async def run_worker(self) -> None:
        while True:
            analysis_id, failure, version = await self.jobs.get()
            try:
                analysis = self.analyses[analysis_id]
                await asyncio.sleep(0.25)
                analysis.started_at = datetime.now(UTC)
                analysis.processing_status = ProcessingStatus.PROCESSING
                await asyncio.sleep(0.5)
                analysis.completed_at = datetime.now(UTC)
                if failure:
                    analysis.error_code = failure
                    analysis.processing_status = ProcessingStatus.FAILED
                else:
                    result = sample_result(version)
                    analysis.result = result
                    analysis.segmentation_model_version = result.model_info.segmentation_version
                    analysis.preprocessing_version = result.model_info.preprocessing_version
                    analysis.processing_status = ProcessingStatus.COMPLETED
            finally:
                self.jobs.task_done()


def sample_result(version: str = "mock-1") -> Result:
    """Return illustrative values for a simulated analysis."""
    return Result(
        volume_cm3=12.5,
        max_diameter_mm=29.0,
        region_volumes_cm3={"mock_tumor": 12.5},
        distances_mm=[
            StructureDistance(structure="brain_surface", region="whole_tumor", distance_mm=2.5),
            StructureDistance(structure="brain_surface", region="tumor_core", distance_mm=6.0),
            StructureDistance(structure="brain_surface", region="enhancing_tumor", distance_mm=None),
        ],
        classification=Classification(status=ClassificationStatus.NOT_RUN),
        model_info=ModelInfo(
            segmentation_model="mock-segmentation",
            segmentation_version=version,
            weights_sha256=None,
            preprocessing_version="mock-1",
            classification_model=None,
            classification_version=None,
        ),
    )
