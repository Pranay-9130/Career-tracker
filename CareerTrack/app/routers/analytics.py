from datetime import date
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.dependencies import get_current_user
from app.models.application import Application, ApplicationStatusHistory
from app.models.interview import Interview
from app.models.resume import Resume
from app.models.user import ApplicationGoal, User
from app.utils.constants import INTERVIEW_STAGE_STATUSES, OFFER_STATUSES, SHORTLISTED_OR_BEYOND_STATUSES

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("")
def get_analytics(
    start_date: date | None = None,
    end_date: date | None = None,
    source: str | None = None,
    resume_id: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(Application)
        .options(
            joinedload(Application.company),
            joinedload(Application.resume),
            joinedload(Application.status_history),
        )
        .filter(Application.is_archived.is_(False))
    )
    if start_date:
        q = q.filter(Application.applied_date >= start_date)
    if end_date:
        q = q.filter(Application.applied_date <= end_date)
    if source:
        q = q.filter(Application.application_source == source)
    if resume_id:
        q = q.filter(Application.resume_id == resume_id)

    apps = q.all()
    total = len(apps)

    # Historical rates using status_history
    ever_shortlisted = 0
    ever_interviewed = 0
    ever_offered = 0
    response_days: list[int] = []

    by_role: dict[str, int] = {}
    by_company: dict[str, int] = {}
    by_source: dict[str, int] = {}
    by_job_type: dict[str, int] = {}
    by_status: dict[str, int] = {}
    monthly_trend: dict[str, int] = {}

    for a in apps:
        hist_statuses = {h.to_status for h in a.status_history} | {a.status}
        if hist_statuses & SHORTLISTED_OR_BEYOND_STATUSES:
            ever_shortlisted += 1
        if hist_statuses & INTERVIEW_STAGE_STATUSES:
            ever_interviewed += 1
        if hist_statuses & OFFER_STATUSES:
            ever_offered += 1

        # First non-initial status change for response time
        first_resp = next(
            (h for h in sorted(a.status_history, key=lambda x: x.changed_at) if h.to_status not in {"Saved / Planning to Apply", "Applied"}),
            None,
        )
        if first_resp:
            delta = (first_resp.changed_at.date() - a.applied_date).days
            if delta >= 0:
                response_days.append(delta)

        by_role[a.job_title] = by_role.get(a.job_title, 0) + 1
        cname = a.company.name if a.company else "Unknown"
        by_company[cname] = by_company.get(cname, 0) + 1
        by_source[a.application_source] = by_source.get(a.application_source, 0) + 1
        by_job_type[a.job_type] = by_job_type.get(a.job_type, 0) + 1
        by_status[a.status] = by_status.get(a.status, 0) + 1
        mk = a.applied_date.strftime("%Y-%m")
        monthly_trend[mk] = monthly_trend.get(mk, 0) + 1

    interviews = db.query(Interview).all()
    completed_interviews = [i for i in interviews if i.result in {"Passed", "Failed", "Completed"}]
    passed_interviews = [i for i in interviews if i.result == "Passed"]

    resumes = db.query(Resume).filter(Resume.is_archived.is_(False)).all()
    resume_perf = []
    for r in resumes:
        r_apps = [a for a in apps if a.resume_id == r.id]
        rt = len(r_apps)
        rs = sum(1 for a in r_apps if ({h.to_status for h in a.status_history} | {a.status}) & SHORTLISTED_OR_BEYOND_STATUSES)
        resume_perf.append({
            "name": f"{r.name} ({r.version})",
            "total": rt,
            "shortlisted": rs,
            "rate": round((rs / rt) * 100, 1) if rt else 0.0,
        })

    goals = db.query(ApplicationGoal).filter(ApplicationGoal.user_id == user.id).first()

    return {
        "success": True,
        "data": {
            "total_applications": total,
            "rates": {
                "shortlist_rate": round((ever_shortlisted / total) * 100, 1) if total else 0.0,
                "shortlist_num": ever_shortlisted,
                "shortlist_den": total,
                "interview_rate": round((ever_interviewed / total) * 100, 1) if total else 0.0,
                "interview_num": ever_interviewed,
                "interview_den": total,
                "offer_conversion_rate": round((ever_offered / ever_interviewed) * 100, 1) if ever_interviewed else 0.0,
                "offer_num": ever_offered,
                "offer_den": ever_interviewed,
                "interview_success_rate": round((len(passed_interviews) / len(completed_interviews)) * 100, 1) if completed_interviews else 0.0,
                "interview_pass_num": len(passed_interviews),
                "interview_pass_den": len(completed_interviews),
                "avg_response_days": round(sum(response_days) / len(response_days), 1) if response_days else None,
                "response_sample_size": len(response_days),
            },
            "charts": {
                "monthly_trend": dict(sorted(monthly_trend.items())),
                "by_role": dict(sorted(by_role.items(), key=lambda x: x[1], reverse=True)[:10]),
                "by_company": dict(sorted(by_company.items(), key=lambda x: x[1], reverse=True)[:10]),
                "by_source": by_source,
                "by_job_type": by_job_type,
                "by_status": by_status,
                "resume_performance": resume_perf,
            },
            "goals": {
                "daily_target": goals.daily_target if goals else 3,
                "weekly_target": goals.weekly_target if goals else 15,
                "monthly_target": goals.monthly_target if goals else 60,
            },
        },
    }
