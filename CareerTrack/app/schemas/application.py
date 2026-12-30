from datetime import date, datetime
from pydantic import BaseModel, Field


class ApplicationCreate(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=200)
    company_website: str | None = None
    industry: str | None = None
    company_location: str | None = None

    job_title: str = Field(..., min_length=1, max_length=200)
    job_id_code: str | None = None
    job_category: str | None = None
    job_type: str = "Full-time"
    work_mode: str = "Work From Office"
    job_location: str | None = None
    salary_stipend: str | None = None
    experience_required: str | None = None
    eligible_graduation_year: str | None = None
    required_skills: str | None = None
    job_description: str | None = None
    responsibilities: str | None = None
    eligibility_requirements: str | None = None
    application_url: str | None = None
    application_deadline: date | None = None

    applied_date: date
    application_source: str = "LinkedIn"
    resume_id: int | None = None
    cover_letter: str | None = None
    status: str = "Applied"
    confirmation_reference: str | None = None
    recruiter_name: str | None = None
    recruiter_email: str | None = None
    recruiter_linkedin: str | None = None
    priority: str = "Medium"
    personal_notes: str | None = None
    follow_up_date: date | None = None
    ignore_duplicate_warning: bool = False


class ApplicationUpdate(BaseModel):
    company_name: str | None = None
    job_title: str | None = None
    job_id_code: str | None = None
    job_category: str | None = None
    job_type: str | None = None
    work_mode: str | None = None
    job_location: str | None = None
    salary_stipend: str | None = None
    experience_required: str | None = None
    eligible_graduation_year: str | None = None
    required_skills: str | None = None
    job_description: str | None = None
    responsibilities: str | None = None
    eligibility_requirements: str | None = None
    application_url: str | None = None
    application_deadline: date | None = None
    applied_date: date | None = None
    application_source: str | None = None
    resume_id: int | None = None
    cover_letter: str | None = None
    status: str | None = None
    status_notes: str | None = None
    confirmation_reference: str | None = None
    recruiter_name: str | None = None
    recruiter_email: str | None = None
    recruiter_linkedin: str | None = None
    priority: str | None = None
    personal_notes: str | None = None
    follow_up_date: date | None = None


class StatusUpdateRequest(BaseModel):
    status: str
    notes: str | None = None


class BulkStatusUpdateRequest(BaseModel):
    application_ids: list[int]
    status: str
    notes: str | None = None


class NoteCreateRequest(BaseModel):
    title: str | None = None
    content: str = Field(..., min_length=1)
