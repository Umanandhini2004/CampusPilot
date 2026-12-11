"""Validated API contracts used by the agent and its tools."""
from datetime import datetime
from enum import Enum
from typing import Any
from pydantic import BaseModel, Field, ConfigDict

class Eligibility(str, Enum):
    ELIGIBLE = "ELIGIBLE"
    INELIGIBLE = "INELIGIBLE"
    NEEDS_VERIFICATION = "NEEDS_VERIFICATION"

class ApplicationStatus(str, Enum):
    NOT_APPLIED = "NOT_APPLIED"
    DRAFT_READY = "DRAFT_READY"
    APPLIED = "APPLIED"
    SHORTLISTED = "SHORTLISTED"
    INTERVIEW_SCHEDULED = "INTERVIEW_SCHEDULED"
    SELECTED = "SELECTED"
    REJECTED = "REJECTED"

class TaskStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"

class StudentProfile(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str = "Arjun Kumar"
    email: str = "arjun.kumar@example.com"
    college: str = "Campus Institute of Technology"
    department: str = "Computer Science"
    current_cgpa: float = Field(8.4, ge=0, le=10)
    active_backlogs: int = Field(0, ge=0)
    graduation_year: int = Field(2027, ge=2020, le=2100)
    skills: list[str] = ["Python", "React", "SQL"]
    resume_reference: str | None = None

class RegisterInput(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=8, max_length=128)

class LoginInput(BaseModel):
    email: str
    password: str

class Opportunity(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    user_id: str
    company: str | None = None
    role: str | None = None
    description: str | None = None
    minimum_cgpa: float | None = None
    eligible_departments: list[str] = []
    max_backlogs: int | None = None
    required_skills: list[str] = []
    compensation: str | None = None
    deadline: datetime | None = None
    application_link: str | None = None
    interview_date: datetime | None = None
    other_conditions: list[str] = []
    extraction_confidence: float = Field(0, ge=0, le=1)
    needs_verification: list[str] = []
    source_hash: str
    eligibility: Eligibility = Eligibility.NEEDS_VERIFICATION
    eligibility_reason: str = "Not checked yet"
    application_status: ApplicationStatus = ApplicationStatus.NOT_APPLIED
    created_at: datetime

class NotificationInput(BaseModel):
    text: str = Field(min_length=20, max_length=100_000)
    source_name: str = "manual-notification.txt"

class ApprovalDecision(BaseModel):
    decision: str = Field(pattern="^(APPROVE|REJECT)$")

class Approval(BaseModel):
    id: str
    user_id: str
    task_id: str
    action: str
    summary: str
    payload: dict[str, Any]
    status: str
    created_at: datetime
    decided_at: datetime | None = None

class AgentLog(BaseModel):
    id: str
    user_id: str
    task_id: str
    step: str
    tool: str
    input_summary: str
    result: str
    approval_status: str | None = None
    error: str | None = None
    timestamp: datetime
