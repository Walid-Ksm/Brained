import asyncio
import os
from contextlib import asynccontextmanager, suppress
from datetime import UTC, date, datetime
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, FastAPI, File, Form, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from .models import (
    Analysis,
    CreateAnalysis,
    ErrorResponse,
    Evolution,
    Exam,
    Health,
    Sequence,
    SequenceType,
    SubmitReview,
)
from .state import ApiError, MockState
from ai.geometry import GeometryError, require_same_grid
from .uploads import read_nifti

PREFIX = "/api/v1"
router = APIRouter(prefix=PREFIX)
SEQUENCE_FIELDS = {item.value for item in SequenceType}


def error_docs(*statuses: int) -> dict:
    return {status: {"model": ErrorResponse} for status in statuses}


def error_response(status: int, code: str, message: str, **details: object) -> JSONResponse:
    body = ErrorResponse(error=code, message=message, details=details)
    return JSONResponse(status_code=status, content=body.model_dump(mode="json"))


@router.get("/health")
async def health() -> Health:
    return Health()


@router.post("/exams", status_code=201, responses=error_docs(400, 415, 422))
async def create_exam(
    request: Request,
    patient_ref: Annotated[str, Form(min_length=1)],
    exam_date: Annotated[date, Form()],
    T1: Annotated[UploadFile, File()],
    T1CE: Annotated[UploadFile, File()],
    T2: Annotated[UploadFile, File()],
    FLAIR: Annotated[UploadFile, File()],
) -> Exam:
    exam_id = str(uuid4())
    sequences = []
    reference = None
    form = await request.form()
    for sequence_type, upload in zip(SequenceType, (T1, T1CE, T2, FLAIR), strict=True):
        if len(form.getlist(sequence_type.value)) != 1:
            raise ApiError(422, "INVALID_REQUEST", "Supply one file per sequence.", sequence=sequence_type)
        try:
            image, checksum = await run_in_threadpool(read_nifti, upload.file, upload.filename or "", sequence_type)
            if reference is None:
                reference = image
            else:
                require_same_grid(reference, image, sequence_type)
        except GeometryError as error:
            status = 415 if error.code == "UNSUPPORTED_FORMAT" else 422
            raise ApiError(status, error.code, str(error), sequence=sequence_type) from error
        sequence_id = str(uuid4())
        sequences.append(Sequence(
            id=sequence_id, exam_id=exam_id, sequence_type=sequence_type, sha256=checksum,
            storage_key=f"mock/{exam_id}/{sequence_id}", dimensions=image.shape,
            voxel_spacing=image.header.get_zooms()[:3], affine=image.affine.tolist(),
        ))
    exam = Exam(
        id=exam_id,
        patient_ref=patient_ref,
        exam_date=exam_date,
        created_at=datetime.now(UTC),
        sequences=sequences,
    )
    request.app.state.mock.exams[exam.id] = exam
    return exam


@router.get("/exams/{id}", responses=error_docs(403, 404, 422))
async def get_exam(request: Request, id: str) -> Exam:
    if request.app.state.allow_failure and request.headers.get("X-Mock-Forbid") == "true":
        raise ApiError(403, "FORBIDDEN", "Access to this exam is forbidden.")
    return request.app.state.mock.exam(id)


@router.post("/analyses", status_code=202, responses=error_docs(404, 409, 422))
async def create_analysis(request: Request, body: CreateAnalysis) -> Analysis:
    dev = request.app.state.allow_failure
    fail = dev and request.headers.get("X-Mock-Fail") == "true"
    restart = dev and request.headers.get("X-Mock-Restart") == "true"
    version = "mock-2" if dev and request.headers.get("X-Mock-Model-Version") == "mock-2" else "mock-1"
    return request.app.state.mock.create_analysis(body.exam_id, fail, restart=restart, version=version)


@router.get("/analyses/{id}", responses=error_docs(404, 422))
async def get_analysis(request: Request, id: str) -> Analysis:
    return request.app.state.mock.analysis(id)


@router.post("/analyses/{id}/retry", status_code=202, responses=error_docs(404, 409, 422))
async def retry_analysis(request: Request, id: str) -> Analysis:
    return request.app.state.mock.retry(id)


@router.post("/analyses/{id}/review", responses=error_docs(404, 409, 422))
async def review_analysis(request: Request, id: str, body: SubmitReview) -> Analysis:
    return request.app.state.mock.review(id, body)


@router.get("/patients/{id}/evolution", responses=error_docs(404, 422))
async def get_evolution(request: Request, id: str) -> Evolution:
    return request.app.state.mock.evolution(id)


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.mock = MockState()
        app.state.allow_failure = os.getenv("MOCK_API_PROFILE") in {"dev", "test"}
        worker = asyncio.create_task(app.state.mock.run_worker())
        try:
            yield
        finally:
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker

    app = FastAPI(
        title="Brain Tumor Platform Mock API",
        version="0.1.0",
        description="Phase 0 prototype contract. All domain responses are marked mock: true.",
        openapi_url=f"{PREFIX}/openapi.json",
        docs_url=f"{PREFIX}/docs",
        redoc_url=None,
        swagger_ui_oauth2_redirect_url=None,
        lifespan=lifespan,
    )

    @app.exception_handler(ApiError)
    async def handle_api_error(_request: Request, exc: ApiError) -> JSONResponse:
        return error_response(exc.status, exc.code, str(exc), **exc.details)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        if request.method == "POST" and request.url.path == f"{PREFIX}/exams":
            missing = [issue["loc"][-1] for issue in errors if issue["type"] == "missing"]
            sequences = sorted(SEQUENCE_FIELDS.intersection(missing))
            if sequences:
                return error_response(422, "MISSING_SEQUENCE", "All four sequences are required.", sequences=sequences)
        fields = [{"field": ".".join(map(str, issue["loc"])), "message": issue["msg"]} for issue in errors]
        return error_response(422, "INVALID_REQUEST", "Request validation failed.", fields=fields)

    @app.exception_handler(HTTPException)
    async def handle_http_error(_request: Request, exc: HTTPException) -> JSONResponse:
        codes = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}
        response = error_response(exc.status_code, codes.get(exc.status_code, "INVALID_REQUEST"), str(exc.detail))
        if exc.headers:
            response.headers.update(exc.headers)
        return response

    app.include_router(router)
    return app


app = create_app()
