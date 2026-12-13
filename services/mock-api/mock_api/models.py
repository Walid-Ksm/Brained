from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class MockResponse(BaseModel):
    mock: Literal[True] = True


class ErrorResponse(MockResponse):
    error: str
    message: str
    details: dict[str, object] = Field(default_factory=dict)


class Health(MockResponse):
    status: Literal["ok"] = "ok"


class SequenceType(StrEnum):
    T1 = "T1"
    T1CE = "T1CE"
    T2 = "T2"
    FLAIR = "FLAIR"


class Sequence(BaseModel):
    id: str
    exam_id: str
    sequence_type: SequenceType
    sha256: str
    storage_key: str
    dimensions: tuple[int, int, int]
    voxel_spacing: tuple[float, float, float]
    affine: list[list[float]]


class Exam(MockResponse):
    id: str
    patient_ref: str
    exam_date: date
    created_at: datetime
    sequences: list[Sequence]


class ProcessingStatus(StrEnum):
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ReviewDecision(StrEnum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class ClassificationStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    FAILED = "FAILED"
    NOT_RUN = "NOT_RUN"


class Classification(BaseModel):
    status: ClassificationStatus
    tumor_type: str | None = None
    score: float | None = Field(default=None, description="Raw model score.")


class StructureDistance(BaseModel):
    structure: str
    region: Literal["whole_tumor", "tumor_core", "enhancing_tumor"]
    distance_mm: float | None


class ModelInfo(BaseModel):
    segmentation_model: str
    segmentation_version: str
    weights_sha256: str | None
    preprocessing_version: str
    classification_model: str | None
    classification_version: str | None


class Result(BaseModel):
    volume_cm3: float
    max_diameter_mm: float
    region_volumes_cm3: dict[str, float]
    distances_mm: list[StructureDistance]
    classification: Classification
    model_info: ModelInfo


class Analysis(MockResponse):
    id: str
    exam_ref: str
    processing_status: ProcessingStatus = ProcessingStatus.QUEUED
    review_status: ReviewDecision | Literal["PENDING"] = "PENDING"
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_code: str | None = None
    attempt_count: int = 1
    segmentation_model_version: str | None = None
    preprocessing_version: str | None = None
    result: Result | None = None


class CreateAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exam_id: str = Field(min_length=1)


class SubmitReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: ReviewDecision
    comment: str | None = None


class Review(BaseModel):
    analysis_id: str
    decision: ReviewDecision
    comment: str | None = None
    doctor_ref: str
    created_at: datetime


class Measurement(BaseModel):
    date: date
    volume_cm3: float
    segmentation_model_version: str


class Evolution(MockResponse):
    measurements: list[Measurement]
    mixed_model_versions: bool
