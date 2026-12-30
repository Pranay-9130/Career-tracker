from datetime import date, datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.dependencies import get_current_user, verify_csrf
from app.models.application import Application
from app.models.calendar import Notification, Reminder
from app.models.interview import Interview
from app.models.user import User

router = APIRouter(prefix="/api/calendar", tags=["Calendar & Reminders"])


class ReminderCreate(BaseModel):
    application_id: int | None = None
    title: str
    description: str | None = None
    reminder_type: str = "Follow-up"
    due_at: datetime


@router.get("/events")
def get_calendar_events(
    start: date | None = None,
    end: date | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    events = []

    apps = (
        db.query(Application)
        .options(joinedload(Application.company))
        .filter(Application.is_archived.is_(False))
        .all()
    )
    for a in apps:
        cname = a.company.name if a.company else ""
        if a.application_deadline:
            if (not start or a.application_deadline >= start) and (not end or a.application_deadline <= end):
                events.append({
                    "id": f"deadline-{a.id}",
                    "type": "deadline",
                    "title": f"Deadline: {cname} - {a.job_title}",
                    "date": a.application_deadline.isoformat(),
                    "time": None,
                    "application_id": a.id,
                })
        if a.follow_up_date:
            if (not start or a.follow_up_date >= start) and (not end or a.follow_up_date <= end):
                events.append({
                    "id": f"followup-{a.id}",
                    "type": "followup",
                    "title": f"Follow-up: {cname} - {a.job_title}",
                    "date": a.follow_up_date.isoformat(),
                    "time": None,
                    "application_id": a.id,
                })

    interviews = (
        db.query(Interview)
        .options(joinedload(Interview.application).joinedload(Application.company))
        .all()
    )
    for i in interviews:
        if (not start or i.scheduled_date >= start) and (not end or i.scheduled_date <= end):
            cname = i.application.company.name if i.application and i.application.company else ""
            events.append({
                "id": f"interview-{i.id}",
                "type": "assessment" if i.round_type in {"Online Assessment", "Aptitude Test", "Coding Test"} else "interview",
                "title": f"{i.round_name}: {cname}",
                "date": i.scheduled_date.isoformat(),
                "time": i.scheduled_time.strftime("%H:%M") if i.scheduled_time else None,
                "application_id": i.application_id,
                "result": i.result,
            })

    reminders = db.query(Reminder).filter(Reminder.is_completed.is_(False)).all()
    for r in reminders:
        r_date = r.due_at.date()
        if (not start or r_date >= start) and (not end or r_date <= end):
            events.append({
                "id": f"reminder-{r.id}",
                "type": "reminder",
                "title": r.title,
                "date": r_date.isoformat(),
                "time": r.due_at.strftime("%H:%M"),
                "application_id": r.application_id,
            })

    events.sort(key=lambda e: (e["date"], e["time"] or "00:00"))
    return {"success": True, "data": events}


@router.get("/reminders")
def list_reminders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    reminders = (
        db.query(Reminder)
        .options(joinedload(Reminder.application).joinedload(Application.company))
        .order_by(Reminder.is_completed.asc(), Reminder.due_at.asc())
        .all()
    )
    # Also compute suggested follow-ups (applied >= 7 days ago, still Applied/Under Review, no pending reminder)
    cutoff = date.today() - timedelta(days=7)
    existing_app_ids = {r.application_id for r in reminders if not r.is_completed and r.application_id}
    stale_apps = (
        db.query(Application)
        .options(joinedload(Application.company))
        .filter(
            Application.is_archived.is_(False),
            Application.applied_date <= cutoff,
            Application.status.in_(["Applied", "Application Acknowledged", "Under Review"]),
        )
        .limit(10)
        .all()
    )
    suggestions = [
        {
            "application_id": a.id,
            "company_name": a.company.name if a.company else "",
            "job_title": a.job_title,
            "applied_date": a.applied_date.isoformat(),
            "reason": f"No response after {(date.today() - a.applied_date).days} days",
        }
        for a in stale_apps
        if a.id not in existing_app_ids
    ]

    return {
        "success": True,
        "data": {
            "reminders": [
                {
                    "id": r.id,
                    "application_id": r.application_id,
                    "company_name": r.application.company.name if r.application and r.application.company else None,
                    "title": r.title,
                    "description": r.description,
                    "reminder_type": r.reminder_type,
                    "due_at": r.due_at.isoformat(),
                    "is_completed": r.is_completed,
                }
                for r in reminders
            ],
            "suggestions": suggestions,
        },
    }


@router.post("/reminders", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf)])
def create_reminder(payload: ReminderCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = Reminder(**payload.model_dump())
    db.add(r)
    db.commit()
    db.refresh(r)
    return {"success": True, "message": "Reminder created", "data": {"id": r.id}}


@router.post("/reminders/{reminder_id}/toggle", dependencies=[Depends(verify_csrf)])
def toggle_reminder(reminder_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.query(Reminder).filter(Reminder.id == reminder_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Reminder not found")
    r.is_completed = not r.is_completed
    r.completed_at = datetime.now() if r.is_completed else None
    db.commit()
    return {"success": True, "message": "Reminder updated", "data": {"is_completed": r.is_completed}}


@router.delete("/reminders/{reminder_id}", dependencies=[Depends(verify_csrf)])
def delete_reminder(reminder_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.query(Reminder).filter(Reminder.id == reminder_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Reminder not found")
    db.delete(r)
    db.commit()
    return {"success": True, "message": "Reminder deleted"}


@router.get("/notifications")
def list_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notifs = db.query(Notification).order_by(Notification.created_at.desc()).limit(20).all()
    unread = sum(1 for n in notifs if not n.is_read)
    return {
        "success": True,
        "data": {
            "unread_count": unread,
            "items": [
                {
                    "id": n.id,
                    "title": n.title,
                    "message": n.message,
                    "category": n.category,
                    "link_url": n.link_url,
                    "is_read": n.is_read,
                    "created_at": n.created_at.isoformat(),
                }
                for n in notifs
            ],
        },
    }


@router.post("/notifications/read-all", dependencies=[Depends(verify_csrf)])
def mark_all_notifications_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(Notification.is_read.is_(False)).update({"is_read": True})
    db.commit()
    return {"success": True, "message": "All notifications marked as read"}
