import time
from collections import defaultdict, deque
from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.db import get_db
from app.llm.cds import (
    MAX_BYTES,
    add_for_student,
    clean_college_name,
    ingest_admin_cds_file,
    ingest_manual_cds_pdf,
    list_all_cds,
    list_for_student,
    remove_for_student,
    update_admin_cds,
)
from app.llm.gemini_client import LLMError
from app.routers.admin import require_admin
from app.routers.students import _authorize_student_access
from app.security import PbUser, get_current_pb_user

router = APIRouter(prefix="/api/students/{student_id}/cds", tags=["cds"])
admin_cds_router = APIRouter(prefix="/api/admin/cds", tags=["admin-cds"])
_hits: dict[str, deque] = defaultdict(deque)


class CdsRequest(BaseModel):
    college: str = Field(min_length=3, max_length=80, pattern=r"^[A-Za-z0-9 .,&'()\-]+$")


def _access(student_id: str, user: Annotated[PbUser, Depends(get_current_pb_user)],
            conn: Annotated[psycopg.Connection[Any], Depends(get_db)]) -> PbUser:
    _authorize_student_access(conn, user, student_id)
    return user


@router.get("")
def list_cds(student_id: str, _: Annotated[PbUser, Depends(_access)]):
    return list_for_student(student_id)


@router.post("")
def fetch_cds(student_id: str, body: CdsRequest, user: Annotated[PbUser, Depends(_access)],
              settings: Annotated[Settings, Depends(get_settings)]):
    q, now = _hits[user.id], time.monotonic()
    while q and now - q[0] > 3600:
        q.popleft()
    if len(q) >= 15:
        raise HTTPException(429, "Too many searches. Try again in an hour.")
    q.append(now)
    try:
        cleaned = clean_college_name(body.college)
        if len(cleaned) < 3:
            raise HTTPException(422, "Please enter a valid college name.")
        return add_for_student(student_id, cleaned, settings)
    except LLMError as exc:
        raise HTTPException(502, "Search failed. Please try again.") from exc


@router.delete("/{college_key}")
def remove_cds(student_id: str, college_key: str, _: Annotated[PbUser, Depends(_access)]):
    removed = remove_for_student(student_id, college_key)
    return {"removed": removed, "college_key": college_key}


@router.post("/upload")
async def upload_cds_pdf(
    student_id: str,
    user: Annotated[PbUser, Depends(_access)],
    settings: Annotated[Settings, Depends(get_settings)],
    college: str = Form(..., min_length=3, max_length=80),
    year_label: str | None = Form(default=None),
    file: UploadFile = File(...),
):
    if user.role not in ("counsellor", "admin") or not user.is_active:
        raise HTTPException(403, "Only active counsellors or admins can upload CDS PDFs.")
    cleaned = clean_college_name(college)
    if len(cleaned) < 3:
        raise HTTPException(422, "Please enter a valid college name.")
    raw = await file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or not raw.startswith(b"%PDF"):
        raise HTTPException(422, "Please upload a valid PDF file under 10 MB.")
    try:
        return ingest_manual_cds_pdf(student_id, cleaned, raw, settings, year_label=year_label)
    except LLMError as exc:
        raise HTTPException(502, "Failed to parse uploaded CDS PDF.") from exc


class AdminCdsPatchRequest(BaseModel):
    college_name: str | None = None
    year_label: str | None = None
    source_url: str | None = None
    data: dict[str, Any] | None = None
    is_verified: bool | None = None


@admin_cds_router.get("")
def admin_list_cds(_: Annotated[PbUser, Depends(require_admin)]):
    return list_all_cds()


@admin_cds_router.post("/upload")
async def admin_upload_cds(
    admin: Annotated[PbUser, Depends(require_admin)],
    settings: Annotated[Settings, Depends(get_settings)],
    college: str = Form(..., min_length=3, max_length=80),
    year_label: str | None = Form(default=None),
    file: UploadFile = File(...),
):
    cleaned = clean_college_name(college)
    if len(cleaned) < 3:
        raise HTTPException(422, "Please enter a valid college name.")
    raw = await file.read(MAX_BYTES + 1)
    fname = file.filename or "cds.pdf"
    is_pdf = raw.startswith(b"%PDF")
    is_xlsx = raw.startswith(b"PK") and fname.lower().endswith((".xlsx", ".xlsm"))
    if len(raw) > MAX_BYTES or not (is_pdf or is_xlsx):
        raise HTTPException(422, "Please upload a valid PDF or XLSX file under 10 MB.")
    try:
        return ingest_admin_cds_file(cleaned, raw, fname, settings, year_label=year_label)
    except LLMError as exc:
        raise HTTPException(502, "Failed to parse uploaded CDS file.") from exc


@admin_cds_router.patch("/{college_key}")
def admin_update_cds(
    college_key: str,
    body: AdminCdsPatchRequest,
    admin: Annotated[PbUser, Depends(require_admin)],
):
    updated = update_admin_cds(
        college_key,
        college_name=body.college_name,
        year_label=body.year_label,
        source_url=body.source_url,
        data=body.data,
        is_verified=body.is_verified,
        admin_id=admin.id,
    )
    if not updated:
        raise HTTPException(404, "CDS entry not found")
    return updated
