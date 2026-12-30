from datetime import date, time
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.dependencies import get_current_user, verify_csrf
from app.models.application import Application
from app.models.interview import Interview
from app.models.user import User
from app.utils.helpers import log_activity

router = APIRouter(prefix="/api/interviews", tags=["Interviews"])


class InterviewCreate(BaseModel):
    application_id: int
    round_name: str
    round_number: int = 1
    round_type: str = "Technical Interview"
    scheduled_date: date
    scheduled_time: time | None = None
    timezone: str = "Asia/Kolkata"
    duration_minutes: int = 60
    mode: str = "Online"
    meeting_url: str | None = None
    venue: str | None = None
    interviewer_details: str | None = None
    preparation_notes: str | None = None
    result: str = "Scheduled"


class InterviewUpdate(BaseModel):
    round_name: str | None = None
    round_number: int | None = None
    round_type: str | None = None
    scheduled_date: date | None = None
    scheduled_time: time | None = None
    duration_minutes: int | None = None
    mode: str | None = None
    meeting_url: str | None = None
    venue: str | None = None
    interviewer_details: str | None = None
    preparation_notes: str | None = None
    questions_asked: str | None = None
    feedback: str | None = None
    result: str | None = None
    next_round_info: str | None = None


def _serialize_interview(i: Interview) -> dict:
    return {
        "id": i.id,
        "application_id": i.application_id,
        "company_name": i.application.company.name if i.application and i.application.company else "",
        "job_title": i.application.job_title if i.application else "",
        "round_name": i.round_name,
        "round_number": i.round_number,
        "round_type": i.round_type,
        "scheduled_date": i.scheduled_date.isoformat(),
        "scheduled_time": i.scheduled_time.strftime("%H:%M") if i.scheduled_time else None,
        "timezone": i.timezone,
        "duration_minutes": i.duration_minutes,
        "mode": i.mode,
        "meeting_url": i.meeting_url,
        "venue": i.venue,
        "interviewer_details": i.interviewer_details,
        "preparation_notes": i.preparation_notes,
        "questions_asked": i.questions_asked,
        "feedback": i.feedback,
        "result": i.result,
        "next_round_info": i.next_round_info,
    }


@router.get("")
def list_interviews(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    interviews = (
        db.query(Interview)
        .options(joinedload(Interview.application).joinedload(Application.company))
        .order_by(Interview.scheduled_date.asc(), Interview.scheduled_time.asc())
        .all()
    )
    today = date.today()
    upcoming = [_serialize_interview(i) for i in interviews if i.scheduled_date >= today and i.result in {"Scheduled", "Rescheduled"}]
    completed = [_serialize_interview(i) for i in interviews if not (i.scheduled_date >= today and i.result in {"Scheduled", "Rescheduled"})]
    return {"success": True, "data": {"upcoming": upcoming, "completed": completed}}


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf)])
def create_interview(payload: InterviewCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = db.query(Application).filter(Application.id == payload.application_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")
    interview = Interview(**payload.model_dump())
    db.add(interview)
    db.flush()
    log_activity(db, "schedule_interview", "interview", f"Scheduled {interview.round_name} for {app.job_title}", entity_id=interview.id)
    db.commit()
    db.refresh(interview)
    return {"success": True, "message": "Interview scheduled", "data": {"id": interview.id}}


@router.patch("/{interview_id}", dependencies=[Depends(verify_csrf)])
def update_interview(
    interview_id: int,
    payload: InterviewUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    interview = db.query(Interview).filter(Interview.id == interview_id).first()
    if not interview:
        raise HTTPException(status_code=404, detail="Interview not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(interview, k, v)
    log_activity(db, "update_interview", "interview", f"Updated {interview.round_name}", entity_id=interview.id)
    db.commit()
    return {"success": True, "message": "Interview updated"}


@router.delete("/{interview_id}", dependencies=[Depends(verify_csrf)])
def delete_interview(interview_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    interview = db.query(Interview).filter(Interview.id == interview_id).first()
    if not interview:
        raise HTTPException(status_code=404, detail="Interview not found")
    db.delete(interview)
    db.commit()
    return {"success": True, "message": "Interview deleted"}
