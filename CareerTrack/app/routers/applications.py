import math
from datetime import date, datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import asc, desc, or_
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.dependencies import get_current_user, verify_csrf
from app.models.application import Application, ApplicationNote, ApplicationStatusHistory
from app.models.company import Company
from app.models.resume import Resume
from app.models.user import User
from app.schemas.application import (
    ApplicationCreate,
    ApplicationUpdate,
    BulkStatusUpdateRequest,
    NoteCreateRequest,
    StatusUpdateRequest,
)
from app.utils.constants import KANBAN_COLUMNS
from app.utils.helpers import log_activity, normalize_text

router = APIRouter(prefix="/api/applications", tags=["Applications"])


def _get_or_create_company(db: Session, name: str, website: str | None = None, industry: str | None = None, location: str | None = None) -> Company:
    norm = normalize_text(name)
    company = db.query(Company).filter(Company.normalized_name == norm).first()
    if company:
        if website and not company.website:
            company.website = website
        if industry and not company.industry:
            company.industry = industry
        if location and not company.location:
            company.location = location
        return company
    company = Company(
        name=name.strip(),
        normalized_name=norm,
        website=website,
        industry=industry,
        location=location,
    )
    db.add(company)
    db.flush()
    return company


def _serialize_app(app: Application) -> dict:
    return {
        "id": app.id,
        "company_id": app.company_id,
        "company_name": app.company.name if app.company else "",
        "company_website": app.company.website if app.company else None,
        "company_location": app.company.location if app.company else None,
        "industry": app.company.industry if app.company else None,
        "resume_id": app.resume_id,
        "resume_label": f"{app.resume.name} ({app.resume.version})" if app.resume else None,
        "job_title": app.job_title,
        "job_id_code": app.job_id_code,
        "job_category": app.job_category,
        "job_type": app.job_type,
        "work_mode": app.work_mode,
        "job_location": app.job_location,
        "salary_stipend": app.salary_stipend,
        "experience_required": app.experience_required,
        "eligible_graduation_year": app.eligible_graduation_year,
        "required_skills": app.required_skills,
        "job_description": app.job_description,
        "responsibilities": app.responsibilities,
        "eligibility_requirements": app.eligibility_requirements,
        "application_url": app.application_url,
        "application_deadline": app.application_deadline.isoformat() if app.application_deadline else None,
        "applied_date": app.applied_date.isoformat(),
        "application_source": app.application_source,
        "cover_letter": app.cover_letter,
        "status": app.status,
        "confirmation_reference": app.confirmation_reference,
        "recruiter_name": app.recruiter_name,
        "recruiter_email": app.recruiter_email,
        "recruiter_linkedin": app.recruiter_linkedin,
        "priority": app.priority,
        "personal_notes": app.personal_notes,
        "follow_up_date": app.follow_up_date.isoformat() if app.follow_up_date else None,
        "is_archived": app.is_archived,
        "created_at": app.created_at.isoformat(),
        "updated_at": app.updated_at.isoformat(),
    }


@router.get("")
def list_applications(
    q: str | None = None,
    status_filter: list[str] | None = Query(default=None, alias="status"),
    job_type: list[str] | None = Query(default=None),
    source: list[str] | None = Query(default=None),
    priority: list[str] | None = Query(default=None),
    resume_id: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    archived: bool = False,
    sort_by: str = "applied_date",
    sort_dir: str = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = (
        db.query(Application)
        .join(Company, Application.company_id == Company.id)
        .options(joinedload(Application.company), joinedload(Application.resume))
        .filter(Application.is_archived.is_(archived))
    )

    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Company.name.ilike(like),
                Application.job_title.ilike(like),
                Application.job_id_code.ilike(like),
                Application.job_location.ilike(like),
            )
        )
    if status_filter:
        query = query.filter(Application.status.in_(status_filter))
    if job_type:
        query = query.filter(Application.job_type.in_(job_type))
    if source:
        query = query.filter(Application.application_source.in_(source))
    if priority:
        query = query.filter(Application.priority.in_(priority))
    if resume_id:
        query = query.filter(Application.resume_id == resume_id)
    if start_date:
        query = query.filter(Application.applied_date >= start_date)
    if end_date:
        query = query.filter(Application.applied_date <= end_date)

    total = query.count()

    sort_col_map = {
        "applied_date": Application.applied_date,
        "updated_at": Application.updated_at,
        "company_name": Company.name,
        "job_title": Application.job_title,
        "status": Application.status,
        "priority": Application.priority,
    }
    sort_col = sort_col_map.get(sort_by, Application.applied_date)
    order_fn = desc if sort_dir.lower() == "desc" else asc
    items = (
        query.order_by(order_fn(sort_col), desc(Application.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return {
        "success": True,
        "data": {
            "items": [_serialize_app(a) for a in items],
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": max(1, math.ceil(total / page_size)),
        },
    }


@router.get("/kanban")
def get_kanban_board(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    apps = (
        db.query(Application)
        .options(joinedload(Application.company), joinedload(Application.resume))
        .filter(Application.is_archived.is_(False))
        .order_by(Application.updated_at.desc())
        .all()
    )

    columns = []
    for col in KANBAN_COLUMNS:
        col_apps = [a for a in apps if a.status in col["statuses"]]
        columns.append({
            "id": col["id"],
            "title": col["title"],
            "default_status": col["default_status"],
            "cards": [
                {
                    "id": a.id,
                    "company_name": a.company.name if a.company else "",
                    "job_title": a.job_title,
                    "applied_date": a.applied_date.isoformat(),
                    "status": a.status,
                    "priority": a.priority,
                    "resume_label": f"{a.resume.name} ({a.resume.version})" if a.resume else None,
                    "follow_up_date": a.follow_up_date.isoformat() if a.follow_up_date else None,
                }
                for a in col_apps
            ],
        })
    return {"success": True, "data": columns}


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf)])
def create_application(
    payload: ApplicationCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    norm_company = normalize_text(payload.company_name)
    norm_title = normalize_text(payload.job_title)

    if not payload.ignore_duplicate_warning:
        existing_company = db.query(Company).filter(Company.normalized_name == norm_company).first()
        duplicates = []
        if existing_company:
            cand = (
                db.query(Application)
                .filter(Application.company_id == existing_company.id, Application.is_archived.is_(False))
                .all()
            )
            for c in cand:
                same_title = normalize_text(c.job_title) == norm_title
                same_job_id = bool(payload.job_id_code and c.job_id_code and payload.job_id_code.strip().lower() == c.job_id_code.strip().lower())
                same_url = bool(payload.application_url and c.application_url and payload.application_url.strip().lower() == c.application_url.strip().lower())
                if same_title or same_job_id or same_url:
                    duplicates.append({
                        "id": c.id,
                        "job_title": c.job_title,
                        "applied_date": c.applied_date.isoformat(),
                        "status": c.status,
                    })
        if duplicates:
            return {
                "success": False,
                "duplicate_warning": True,
                "message": "Potential duplicate application detected.",
                "duplicates": duplicates,
            }

    company = _get_or_create_company(
        db,
        payload.company_name,
        website=payload.company_website,
        industry=payload.industry,
        location=payload.company_location,
    )

    app = Application(
        company_id=company.id,
        resume_id=payload.resume_id,
        job_title=payload.job_title.strip(),
        job_id_code=payload.job_id_code,
        job_category=payload.job_category,
        job_type=payload.job_type,
        work_mode=payload.work_mode,
        job_location=payload.job_location,
        salary_stipend=payload.salary_stipend,
        experience_required=payload.experience_required,
        eligible_graduation_year=payload.eligible_graduation_year,
        required_skills=payload.required_skills,
        job_description=payload.job_description,
        responsibilities=payload.responsibilities,
        eligibility_requirements=payload.eligibility_requirements,
        application_url=payload.application_url,
        application_deadline=payload.application_deadline,
        applied_date=payload.applied_date,
        application_source=payload.application_source,
        cover_letter=payload.cover_letter,
        status=payload.status,
        confirmation_reference=payload.confirmation_reference,
        recruiter_name=payload.recruiter_name,
        recruiter_email=payload.recruiter_email,
        recruiter_linkedin=payload.recruiter_linkedin,
        priority=payload.priority,
        personal_notes=payload.personal_notes,
        follow_up_date=payload.follow_up_date,
    )
    db.add(app)
    db.flush()

    db.add(
        ApplicationStatusHistory(
            application_id=app.id,
            from_status=None,
            to_status=app.status,
            notes="Application created",
        )
    )
    log_activity(
        db,
        "create_application",
        "application",
        f"Added {app.job_title} at {company.name}",
        entity_id=app.id,
    )
    db.commit()
    db.refresh(app)
    return {"success": True, "message": "Application created", "data": _serialize_app(app)}


@router.get("/{application_id}")
def get_application_detail(
    application_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app = (
        db.query(Application)
        .options(
            joinedload(Application.company),
            joinedload(Application.resume),
            joinedload(Application.status_history),
            joinedload(Application.interviews),
            joinedload(Application.notes_list),
            joinedload(Application.reminders),
            joinedload(Application.emails),
        )
        .filter(Application.id == application_id)
        .first()
    )
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    data = _serialize_app(app)
    data["status_history"] = [
        {
            "id": h.id,
            "from_status": h.from_status,
            "to_status": h.to_status,
            "notes": h.notes,
            "changed_at": h.changed_at.isoformat(),
        }
        for h in app.status_history
    ]
    data["interviews"] = [
        {
            "id": i.id,
            "round_name": i.round_name,
            "round_number": i.round_number,
            "round_type": i.round_type,
            "scheduled_date": i.scheduled_date.isoformat(),
            "scheduled_time": i.scheduled_time.strftime("%H:%M") if i.scheduled_time else None,
            "mode": i.mode,
            "meeting_url": i.meeting_url,
            "venue": i.venue,
            "result": i.result,
            "preparation_notes": i.preparation_notes,
            "questions_asked": i.questions_asked,
            "feedback": i.feedback,
        }
        for i in app.interviews
    ]
    data["notes_list"] = [
        {
            "id": n.id,
            "title": n.title,
            "content": n.content,
            "created_at": n.created_at.isoformat(),
        }
        for n in app.notes_list
    ]
    data["emails"] = [
        {
            "id": e.id,
            "subject": e.subject,
            "sender": e.sender,
            "received_at": e.received_at.isoformat(),
            "detected_category": e.detected_category,
            "snippet": e.snippet,
        }
        for e in app.emails
    ]
    return {"success": True, "data": data}


@router.patch("/{application_id}", dependencies=[Depends(verify_csrf)])
def update_application(
    application_id: int,
    payload: ApplicationUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app = db.query(Application).options(joinedload(Application.company)).filter(Application.id == application_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    update_data = payload.model_dump(exclude_unset=True)
    if "company_name" in update_data and update_data["company_name"]:
        company = _get_or_create_company(db, update_data.pop("company_name"))
        app.company_id = company.id

    old_status = app.status
    new_status = update_data.get("status")
    status_notes = update_data.pop("status_notes", None)

    for k, v in update_data.items():
        setattr(app, k, v)

    if new_status and new_status != old_status:
        db.add(
            ApplicationStatusHistory(
                application_id=app.id,
                from_status=old_status,
                to_status=new_status,
                notes=status_notes,
            )
        )
        log_activity(
            db,
            "status_change",
            "application",
            f"Updated {app.job_title} status: {old_status} -> {new_status}",
            entity_id=app.id,
        )
    else:
        log_activity(db, "update_application", "application", f"Updated {app.job_title}", entity_id=app.id)

    db.commit()
    db.refresh(app)
    return {"success": True, "message": "Application updated", "data": _serialize_app(app)}


@router.post("/{application_id}/status", dependencies=[Depends(verify_csrf)])
def update_application_status(
    application_id: int,
    payload: StatusUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app = db.query(Application).options(joinedload(Application.company)).filter(Application.id == application_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    old_status = app.status
    if payload.status != old_status:
        app.status = payload.status
        db.add(
            ApplicationStatusHistory(
                application_id=app.id,
                from_status=old_status,
                to_status=payload.status,
                notes=payload.notes,
            )
        )
        log_activity(
            db,
            "status_change",
            "application",
            f"{app.company.name if app.company else ''} - {app.job_title}: {old_status} -> {payload.status}",
            entity_id=app.id,
        )
        db.commit()
    return {"success": True, "message": "Status updated", "data": {"id": app.id, "status": app.status}}


@router.post("/bulk-status", dependencies=[Depends(verify_csrf)])
def bulk_update_status(
    payload: BulkStatusUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    apps = db.query(Application).filter(Application.id.in_(payload.application_ids)).all()
    for app in apps:
        if app.status != payload.status:
            old_status = app.status
            app.status = payload.status
            db.add(
                ApplicationStatusHistory(
                    application_id=app.id,
                    from_status=old_status,
                    to_status=payload.status,
                    notes=payload.notes or "Bulk status update",
                )
            )
    log_activity(db, "bulk_status", "application", f"Bulk updated {len(apps)} applications to {payload.status}")
    db.commit()
    return {"success": True, "message": f"Updated {len(apps)} applications"}


@router.post("/{application_id}/archive", dependencies=[Depends(verify_csrf)])
def archive_application(application_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = db.query(Application).filter(Application.id == application_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")
    app.is_archived = True
    log_activity(db, "archive_application", "application", f"Archived {app.job_title}", entity_id=app.id)
    db.commit()
    return {"success": True, "message": "Application archived"}


@router.post("/{application_id}/restore", dependencies=[Depends(verify_csrf)])
def restore_application(application_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = db.query(Application).filter(Application.id == application_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")
    app.is_archived = False
    log_activity(db, "restore_application", "application", f"Restored {app.job_title}", entity_id=app.id)
    db.commit()
    return {"success": True, "message": "Application restored"}


@router.post("/{application_id}/notes", dependencies=[Depends(verify_csrf)])
def add_application_note(
    application_id: int,
    payload: NoteCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app = db.query(Application).filter(Application.id == application_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")
    note = ApplicationNote(application_id=application_id, title=payload.title, content=payload.content)
    db.add(note)
    db.commit()
    db.refresh(note)
    return {
        "success": True,
        "message": "Note added",
        "data": {"id": note.id, "title": note.title, "content": note.content, "created_at": note.created_at.isoformat()},
    }
