from datetime import date, datetime, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.dependencies import get_current_user
from app.models.activity import ActivityLog
from app.models.application import Application, ApplicationStatusHistory
from app.models.calendar import Notification, Reminder
from app.models.company import Company
from app.models.interview import Interview
from app.models.resume import Resume
from app.models.user import ApplicationGoal, User
from app.utils.constants import (
    INTERVIEW_STAGE_STATUSES,
    OFFER_STATUSES,
    SHORTLISTED_OR_BEYOND_STATUSES,
)

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


def _resolve_date_range(range_key: str, start_date: date | None, end_date: date | None) -> tuple[date | None, date | None]:
    today = date.today()
    if range_key == "today":
        return today, today
    if range_key == "7d":
        return today - timedelta(days=6), today
    if range_key == "30d":
        return today - timedelta(days=29), today
    if range_key == "month":
        return today.replace(day=1), today
    if range_key == "custom":
        return start_date, end_date
    return None, None


@router.get("/summary")
def get_dashboard_summary(
    date_range: str = Query("all", pattern="^(all|today|7d|30d|month|custom)$"),
    start_date: date | None = None,
    end_date: date | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    d_start, d_end = _resolve_date_range(date_range, start_date, end_date)
    today = date.today()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)

    base_q = db.query(Application).filter(Application.is_archived.is_(False))
    if d_start:
        base_q = base_q.filter(Application.applied_date >= d_start)
    if d_end:
        base_q = base_q.filter(Application.applied_date <= d_end)

    apps = base_q.options(joinedload(Application.company), joinedload(Application.resume)).all()

    total_apps = len(apps)
    submitted_today = sum(1 for a in apps if a.applied_date == today)
    submitted_this_week = sum(1 for a in apps if a.applied_date >= week_start)
    submitted_this_month = sum(1 for a in apps if a.applied_date >= month_start)
    awaiting_response = sum(
        1 for a in apps if a.status in {"Applied", "Application Acknowledged", "Under Review"}
    )
    shortlisted = sum(1 for a in apps if a.status in SHORTLISTED_OR_BEYOND_STATUSES)
    rejected = sum(1 for a in apps if a.status == "Rejected")
    selected = sum(1 for a in apps if a.status == "Selected")
    offers_received = sum(1 for a in apps if a.status in OFFER_STATUSES)

    upcoming_interviews_q = (
        db.query(Interview)
        .join(Application, Interview.application_id == Application.id)
        .options(joinedload(Interview.application).joinedload(Application.company))
        .filter(
            Application.is_archived.is_(False),
            Interview.scheduled_date >= today,
            Interview.result == "Scheduled",
        )
        .order_by(Interview.scheduled_date.asc(), Interview.scheduled_time.asc())
        .all()
    )

    upcoming_assessments = [
        i for i in upcoming_interviews_q if i.round_type in {"Online Assessment", "Aptitude Test", "Coding Test"}
    ]
    upcoming_interviews = [
        i for i in upcoming_interviews_q if i.round_type not in {"Online Assessment", "Aptitude Test", "Coding Test"}
    ]

    # Distributions
    status_counts: dict[str, int] = {}
    role_counts: dict[str, int] = {}
    company_counts: dict[str, int] = {}
    source_counts: dict[str, int] = {}
    weekly_counts: dict[str, int] = {}

    for a in apps:
        status_counts[a.status] = status_counts.get(a.status, 0) + 1
        role_counts[a.job_title] = role_counts.get(a.job_title, 0) + 1
        cname = a.company.name if a.company else "Unknown"
        company_counts[cname] = company_counts.get(cname, 0) + 1
        source_counts[a.application_source] = source_counts.get(a.application_source, 0) + 1
        wk = a.applied_date.strftime("%Y-W%W")
        weekly_counts[wk] = weekly_counts.get(wk, 0) + 1

    # Resume performance
    resumes = db.query(Resume).filter(Resume.is_archived.is_(False)).all()
    resume_perf = []
    for r in resumes:
        r_apps = [a for a in apps if a.resume_id == r.id]
        r_total = len(r_apps)
        r_short = sum(1 for a in r_apps if a.status in SHORTLISTED_OR_BEYOND_STATUSES)
        r_interviews = sum(1 for a in r_apps if a.status in INTERVIEW_STAGE_STATUSES)
        r_offers = sum(1 for a in r_apps if a.status in OFFER_STATUSES)
        resume_perf.append({
            "id": r.id,
            "name": f"{r.name} ({r.version})",
            "applications": r_total,
            "shortlisted": r_short,
            "interviews": r_interviews,
            "offers": r_offers,
            "shortlist_rate": round((r_short / r_total) * 100, 1) if r_total else 0.0,
        })

    # Funnel
    funnel = {
        "Applied": total_apps,
        "Shortlisted": shortlisted,
        "Interview": sum(1 for a in apps if a.status in INTERVIEW_STAGE_STATUSES),
        "Offer": offers_received,
    }

    # Recent applications, pending follow-ups, recent activity
    recent_apps = (
        db.query(Application)
        .options(joinedload(Application.company))
        .filter(Application.is_archived.is_(False))
        .order_by(Application.created_at.desc())
        .limit(6)
        .all()
    )

    pending_followups = (
        db.query(Reminder)
        .filter(Reminder.is_completed.is_(False))
        .order_by(Reminder.due_at.asc())
        .limit(6)
        .all()
    )

    recent_activity = (
        db.query(ActivityLog).order_by(ActivityLog.created_at.desc()).limit(8).all()
    )

    goals = db.query(ApplicationGoal).filter(ApplicationGoal.user_id == user.id).first()

    return {
        "success": True,
        "data": {
            "cards": {
                "total_applications": total_apps,
                "submitted_today": submitted_today,
                "submitted_this_week": submitted_this_week,
                "awaiting_response": awaiting_response,
                "shortlisted": shortlisted,
                "upcoming_assessments": len(upcoming_assessments),
                "upcoming_interviews": len(upcoming_interviews),
                "rejected": rejected,
                "selected": selected,
                "offers_received": offers_received,
            },
            "charts": {
                "status_distribution": status_counts,
                "weekly_activity": dict(sorted(weekly_counts.items())[-8:]),
                "by_role": dict(sorted(role_counts.items(), key=lambda x: x[1], reverse=True)[:8]),
                "by_company": dict(sorted(company_counts.items(), key=lambda x: x[1], reverse=True)[:8]),
                "by_source": source_counts,
                "resume_performance": resume_perf,
                "funnel": funnel,
            },
            "recent_applications": [
                {
                    "id": a.id,
                    "company_name": a.company.name if a.company else "",
                    "job_title": a.job_title,
                    "status": a.status,
                    "applied_date": a.applied_date.isoformat(),
                    "priority": a.priority,
                }
                for a in recent_apps
            ],
            "upcoming_interviews": [
                {
                    "id": i.id,
                    "application_id": i.application_id,
                    "company_name": i.application.company.name if i.application and i.application.company else "",
                    "job_title": i.application.job_title if i.application else "",
                    "round_name": i.round_name,
                    "round_type": i.round_type,
                    "scheduled_date": i.scheduled_date.isoformat(),
                    "scheduled_time": i.scheduled_time.strftime("%H:%M") if i.scheduled_time else None,
                    "mode": i.mode,
                    "meeting_url": i.meeting_url,
                }
                for i in upcoming_interviews_q[:6]
            ],
            "pending_followups": [
                {
                    "id": r.id,
                    "title": r.title,
                    "reminder_type": r.reminder_type,
                    "due_at": r.due_at.isoformat(),
                    "application_id": r.application_id,
                }
                for r in pending_followups
            ],
            "recent_activity": [
                {
                    "id": act.id,
                    "action": act.action,
                    "summary": act.summary,
                    "created_at": act.created_at.isoformat(),
                }
                for act in recent_activity
            ],
            "goals": {
                "daily_target": goals.daily_target if goals else 3,
                "weekly_target": goals.weekly_target if goals else 15,
                "monthly_target": goals.monthly_target if goals else 60,
                "daily_actual": submitted_today,
                "weekly_actual": submitted_this_week,
                "monthly_actual": submitted_this_month,
            },
        },
    }
