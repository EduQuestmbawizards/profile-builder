from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field


class BootstrapRequest(BaseModel):
    role: str = Field(..., description="Requested role: student or counsellor")
    name: str = Field(..., min_length=1, max_length=120)
    is_minor: bool = False
    guardian_name: str | None = Field(default=None, max_length=120)
    guardian_email: EmailStr | None = None
    invite_code: str | None = Field(default=None, max_length=64)


class InstantSignupRequest(BaseModel):
    role: str = Field(..., description="Requested role: student or counsellor")
    name: str = Field(..., min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    is_minor: bool = False
    guardian_name: str | None = Field(default=None, max_length=120)
    guardian_email: EmailStr | None = None
    invite_code: str | None = Field(default=None, max_length=64)


class UserMeResponse(BaseModel):
    id: str
    role: Literal["student", "counsellor", "admin"]
    name: str
    email: str
    counsellor_status: Literal["pending", "approved", "rejected"] | None
    is_minor: bool
    consent_status: Literal["not_required", "pending", "verified"]
    is_active: bool = True
    counsellor_id: str | None = None
    counsellor_name: str | None = None


class ConsentVerifyRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)
    confirmed: bool = Field(..., description="Must be explicitly true from button click")


class ConsentStatusResponse(BaseModel):
    status: str
    message: str


class InviteCodeCreateRequest(BaseModel):
    max_uses: int = Field(default=25, ge=1, le=500)
    expires_in_days: int | None = Field(default=30, ge=1, le=365)


class InviteCodeResponse(BaseModel):
    id: str
    code: str
    max_uses: int
    uses_count: int
    expires_at: datetime | None
    is_active: bool
    created_at: datetime


class StudentProfileResponse(BaseModel):
    student_id: str
    class_name: str | None = None
    board: str | None = None
    marks: dict[str, Any] = Field(default_factory=dict)
    hobbies: list[Any] = Field(default_factory=list)
    achievements: list[Any] = Field(default_factory=list)
    goals: dict[str, Any] = Field(default_factory=dict)
    countries: list[Any] = Field(default_factory=list)
    budget: str | None = None
    onboarding_step: int = 1
    is_complete: bool = False
    date_of_birth: str | None = None
    citizenship: str | None = None
    expected_graduation_year: int | None = None
    summer_availability: str | None = None
    program_format_preference: str | None = None


class StudentProfileUpdateRequest(BaseModel):
    class_name: str | None = Field(default=None, max_length=64)
    board: str | None = Field(default=None, max_length=64)
    marks: dict[str, Any] = Field(default_factory=dict)
    hobbies: list[Any] = Field(default_factory=list)
    achievements: list[Any] = Field(default_factory=list)
    goals: dict[str, Any] = Field(default_factory=dict)
    countries: list[Any] = Field(default_factory=list)
    budget: str | None = Field(default=None, max_length=120)
    onboarding_step: int = Field(default=1, ge=1, le=6)
    is_complete: bool = False
    date_of_birth: str | None = Field(default=None, max_length=32)
    citizenship: str | None = Field(default=None, max_length=120)
    expected_graduation_year: int | None = Field(default=None, ge=2025, le=2040)
    summer_availability: str | None = Field(default=None, max_length=120)
    program_format_preference: str | None = Field(default=None, max_length=120)


class ProfilerRunRequest(BaseModel):
    follow_up_answers: dict[str, str] = Field(default_factory=dict)


class ProfilerRunResponse(BaseModel):
    profiler_output: dict[str, Any]
    follow_up_answers: dict[str, str] = Field(default_factory=dict)


class StudentReportCreateRequest(BaseModel):
    sections: dict[str, Any] = Field(default_factory=dict)


class StudentReportSummaryResponse(BaseModel):
    id: str
    student_id: str
    status: Literal["draft", "published"]
    requires_review: bool
    sections: dict[str, Any]
    version: int
    created_at: datetime


class AdminOverviewResponse(BaseModel):
    total_students: int
    total_counsellors: int
    pending_counsellor_approvals: int
    pending_consents: int
    total_reports: int


class AdminUserRow(BaseModel):
    id: str
    role: Literal["student", "counsellor", "admin"]
    name: str
    email: str
    counsellor_status: Literal["pending", "approved", "rejected"] | None
    is_minor: bool
    consent_status: Literal["not_required", "pending", "verified"]
    is_active: bool
    created_at: datetime


class AdminUserListResponse(BaseModel):
    items: list[AdminUserRow]
    total: int
    page: int
    page_size: int


class AdminRoadmapTaskItem(BaseModel):
    id: str
    title: str
    due_date: str | None = None
    status: str


class AdminConsentRecordItem(BaseModel):
    id: str
    guardian_name: str
    guardian_email: str
    verified_at: datetime | None = None
    token_expires_at: datetime
    created_at: datetime


class AdminLinkedUserItem(BaseModel):
    id: str
    name: str
    email: str
    is_active: bool
    consent_status: str | None = None
    counsellor_status: str | None = None


class AdminUserDetailResponse(BaseModel):
    user: AdminUserRow
    profile: StudentProfileResponse | None = None
    reports: list[StudentReportSummaryResponse] = Field(default_factory=list)
    roadmap_tasks: list[AdminRoadmapTaskItem] = Field(default_factory=list)
    consent_records: list[AdminConsentRecordItem] = Field(default_factory=list)
    linked_counsellor: AdminLinkedUserItem | None = None
    assigned_students: list[AdminLinkedUserItem] = Field(default_factory=list)


class AdminAssignStudentRequest(BaseModel):
    student_id: str
    counsellor_id: str


class AdminActionResponse(BaseModel):
    status: str
    message: str


class AdminAuditLogItem(BaseModel):
    id: str
    admin_id: str | None = None
    admin_name: str | None = None
    target_user_id: str | None = None
    target_name: str | None = None
    action: str
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class AdminAuditLogListResponse(BaseModel):
    items: list[AdminAuditLogItem]
    total: int
    page: int
    page_size: int


class AskItemRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=600)


class AskItemResponse(BaseModel):
    answer: str
    sources: list[str] = Field(default_factory=list)
    cache_status: str = "miss"


class RoadmapTaskCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=240)
    due_date: str | None = None
    status: Literal["todo", "in_progress", "done"] = "todo"
    opportunity_id: str | None = None


class RoadmapTaskUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=240)
    due_date: str | None = None
    status: Literal["todo", "in_progress", "done"] | None = None


class RoadmapTaskResponse(BaseModel):
    id: str
    student_id: str
    title: str
    due_date: str | None = None
    status: Literal["todo", "in_progress", "done"]
    opportunity_id: str | None = None
    created_at: datetime
    updated_at: datetime


class CounsellorReportUpdateRequest(BaseModel):
    sections: dict[str, Any]


class CounsellorNoteCreateRequest(BaseModel):
    body: str = Field(..., min_length=1, max_length=4000)


class CounsellorNoteResponse(BaseModel):
    id: str
    counsellor_id: str
    student_id: str
    body: str
    created_at: datetime
    updated_at: datetime


class UpcomingDeadlineItem(BaseModel):
    student_id: str
    student_name: str
    source: str  # roadmap | report
    title: str
    due_date: str
    status: str = "upcoming"
