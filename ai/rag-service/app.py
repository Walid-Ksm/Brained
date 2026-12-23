"""Internal authenticated service for optional report narratives."""

import os
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from pydantic import BaseModel, Field

from pipeline import Pipeline

app = FastAPI(title="Brained educational narrative", openapi_url="/api/v1/openapi.json")
pipeline = Pipeline()
bearer = HTTPBearer(auto_error=False)
issuer = os.getenv("OIDC_ISSUER", "http://localhost:8180/realms/brained")
audience = os.getenv("OIDC_AUDIENCE", "brained")
jwks = jwt.PyJWKClient(os.getenv("OIDC_JWKS", issuer + "/protocol/openid-connect/certs"), timeout=5)


class Topic(BaseModel):
    question: str = Field(min_length=1, max_length=400)
    exam_count: int = Field(default=0, ge=0)


class Source(BaseModel):
    chunk_id: str
    title: str
    reference: str
    passage: str
    translation: str
    section: str
    language: str


class Narrative(BaseModel):
    narrative: str
    sources: list[Source]


def authorize(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    if credentials is None:
        raise HTTPException(401, "Valid bearer token required.")
    token = credentials.credentials
    try:
        claims = jwt.decode(token, jwks.get_signing_key_from_jwt(token).key, algorithms=["RS256"],
                            issuer=issuer, audience=audience, options={"require": ["exp", "sub"]})
    except jwt.PyJWTError as error:
        raise HTTPException(401, "Valid bearer token required.") from error
    if claims.get("azp") != "analysis-worker" or "PROCESSOR" not in claims.get("realm_access", {}).get("roles", []):
        raise HTTPException(403, "Only the analysis worker may request a narrative.")


@app.exception_handler(HTTPException)
async def api_error(_request, error):
    code = {401: "UNAUTHORIZED", 403: "FORBIDDEN", 503: "NARRATIVE_UNAVAILABLE"}[error.status_code]
    return JSONResponse(status_code=error.status_code,
                        content={"error": code, "message": error.detail, "details": {}})


@app.get("/health")
@app.get("/api/v1/health")
def health():
    return {"status": "ok"}


@app.post("/api/v1/narratives", dependencies=[Depends(authorize)])
def draft(topic: Topic) -> Narrative:
    try:
        content, sources, _ = pipeline.draft(topic.question, exam_count=topic.exam_count)
        return Narrative(narrative=content, sources=sources)
    except (OSError, ValueError, KeyError, StopIteration) as error:
        raise HTTPException(503, "Narrative validation or retrieval failed.") from error
