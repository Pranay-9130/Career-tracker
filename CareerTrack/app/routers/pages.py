from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user_optional
from app.models.user import User
from app.utils.constants import (
    APPLICATION_SOURCES,
    APPLICATION_STATUSES,
    JOB_TYPES,
    PRIORITIES,
    RESUME_CATEGORIES,
    ROUND_TYPES,
    INTERVIEW_RESULTS,
    WORK_MODES,
)

templates = Jinja2Templates(directory="app/templates")
router = APIRouter(tags=["Pages"])


def _ctx(request: Request, user: User | None, active_page: str, page_title: str, **extra) -> dict:
    return {
        "request": request,
        "user": user,
        "active_page": active_page,
        "page_title": page_title,
        "statuses": APPLICATION_STATUSES,
        "sources": APPLICATION_SOURCES,
        "job_types": JOB_TYPES,
        "work_modes": WORK_MODES,
        "priorities": PRIORITIES,
        "round_types": ROUND_TYPES,
        "interview_results": INTERVIEW_RESULTS,
        "resume_categories": RESUME_CATEGORIES,
        **extra,
    }


def _require_page_auth(user: User | None):
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    return None


@router.get("/login", response_class=HTMLResponse)
def login_page(
    request: Request,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    if user:
        return RedirectResponse(url="/", status_code=302)
    needs_setup = db.query(User).count() == 0
    return templates.TemplateResponse(
        request,
        "login.html",
        {"page_title": "Sign In", "needs_setup": needs_setup},
    )


@router.get("/", response_class=HTMLResponse)
def dashboard_page(request: Request, user: User | None = Depends(get_current_user_optional)):
    if redir := _require_page_auth(user):
        return redir
    return templates.TemplateResponse(request, "dashboard.html", _ctx(request, user, "dashboard", "Dashboard"))


@router.get("/applications", response_class=HTMLResponse)
def applications_page(request: Request, user: User | None = Depends(get_current_user_optional)):
    if redir := _require_page_auth(user):
        return redir
    return templates.TemplateResponse(request, "applications.html", _ctx(request, user, "applications", "My Applications"))


@router.get("/applications/{application_id}", response_class=HTMLResponse)
def application_detail_page(application_id: int, request: Request, user: User | None = Depends(get_current_user_optional)):
    if redir := _require_page_auth(user):
        return redir
    return templates.TemplateResponse(
        request,
        "application_detail.html",
        _ctx(request, user, "applications", "Application Details", application_id=application_id),
    )


@router.get("/pipeline", response_class=HTMLResponse)
def pipeline_page(request: Request, user: User | None = Depends(get_current_user_optional)):
    if redir := _require_page_auth(user):
        return redir
    return templates.TemplateResponse(request, "pipeline.html", _ctx(request, user, "pipeline", "Application Pipeline"))


@router.get("/resumes", response_class=HTMLResponse)
def resumes_page(request: Request, user: User | None = Depends(get_current_user_optional)):
    if redir := _require_page_auth(user):
        return redir
    return templates.TemplateResponse(request, "resumes.html", _ctx(request, user, "resumes", "Resume Vault"))


@router.get("/interviews", response_class=HTMLResponse)
def interviews_page(request: Request, user: User | None = Depends(get_current_user_optional)):
    if redir := _require_page_auth(user):
        return redir
    return templates.TemplateResponse(request, "interviews.html", _ctx(request, user, "interviews", "Interviews & Assessments"))


@router.get("/calendar", response_class=HTMLResponse)
def calendar_page(request: Request, user: User | None = Depends(get_current_user_optional)):
    if redir := _require_page_auth(user):
        return redir
    return templates.TemplateResponse(request, "calendar.html", _ctx(request, user, "calendar", "Calendar"))


@router.get("/gmail-sync", response_class=HTMLResponse)
def gmail_sync_page(request: Request, user: User | None = Depends(get_current_user_optional)):
    if redir := _require_page_auth(user):
        return redir
    return templates.TemplateResponse(request, "gmail_sync.html", _ctx(request, user, "gmail", "Gmail Sync"))


@router.get("/follow-ups", response_class=HTMLResponse)
def followups_page(request: Request, user: User | None = Depends(get_current_user_optional)):
    if redir := _require_page_auth(user):
        return redir
    return templates.TemplateResponse(request, "followups.html", _ctx(request, user, "followups", "Follow-ups"))


@router.get("/ai-assistant", response_class=HTMLResponse)
def ai_assistant_page(request: Request, user: User | None = Depends(get_current_user_optional)):
    if redir := _require_page_auth(user):
        return redir
    return templates.TemplateResponse(request, "ai_assistant.html", _ctx(request, user, "ai", "AI Career Assistant"))


@router.get("/analytics", response_class=HTMLResponse)
def analytics_page(request: Request, user: User | None = Depends(get_current_user_optional)):
    if redir := _require_page_auth(user):
        return redir
    return templates.TemplateResponse(request, "analytics.html", _ctx(request, user, "analytics", "Analytics & Reports"))


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request, user: User | None = Depends(get_current_user_optional)):
    if redir := _require_page_auth(user):
        return redir
    return templates.TemplateResponse(request, "settings.html", _ctx(request, user, "settings", "Settings"))
