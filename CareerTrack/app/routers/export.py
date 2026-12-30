import io
import json
import zipfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_user
from app.models.application import Application, ApplicationStatusHistory
from app.models.interview import Interview
from app.models.resume import Resume
from app.models.user import User

router = APIRouter(prefix="/api/export", tags=["Export & Backup"])
settings = get_settings()


@router.get("/applications.xlsx")
def export_applications_excel(
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Application).options(joinedload(Application.company), joinedload(Application.resume)).filter(Application.is_archived.is_(False))
    if status:
        q = q.filter(Application.status == status)
    apps = q.order_by(Application.applied_date.desc()).all()

    wb = Workbook()
    ws = wb.active
    ws.title = "Applications"
    ws.append([
        "ID", "Company", "Job Title", "Job Type", "Work Mode", "Location",
        "Applied Date", "Status", "Source", "Resume", "Priority", "Follow-up Date", "URL"
    ])
    for a in apps:
        ws.append([
            a.id,
            a.company.name if a.company else "",
            a.job_title,
            a.job_type,
            a.work_mode,
            a.job_location or "",
            a.applied_date.isoformat(),
            a.status,
            a.application_source,
            f"{a.resume.name} ({a.resume.version})" if a.resume else "",
            a.priority,
            a.follow_up_date.isoformat() if a.follow_up_date else "",
            a.application_url or "",
        ])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"careertrack_applications_{datetime.now().strftime('%Y%m%d')}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/data.json")
def export_json(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    apps = db.query(Application).options(joinedload(Application.company)).all()
    resumes = db.query(Resume).all()
    interviews = db.query(Interview).all()
    history = db.query(ApplicationStatusHistory).all()

    payload = {
        "exported_at": datetime.now().isoformat(),
        "applications": [
            {
                "id": a.id,
                "company": a.company.name if a.company else "",
                "job_title": a.job_title,
                "status": a.status,
                "applied_date": a.applied_date.isoformat(),
                "source": a.application_source,
                "priority": a.priority,
                "notes": a.personal_notes,
            }
            for a in apps
        ],
        "resumes": [
            {"id": r.id, "name": r.name, "version": r.version, "target_role": r.target_role, "filename": r.original_filename}
            for r in resumes
        ],
        "interviews": [
            {"id": i.id, "application_id": i.application_id, "round_name": i.round_name, "scheduled_date": i.scheduled_date.isoformat(), "result": i.result}
            for i in interviews
        ],
        "status_history": [
            {"id": h.id, "application_id": h.application_id, "from_status": h.from_status, "to_status": h.to_status, "changed_at": h.changed_at.isoformat()}
            for h in history
        ],
    }
    buf = io.BytesIO(json.dumps(payload, indent=2).encode("utf-8"))
    return StreamingResponse(
        buf,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="careertrack_export_{datetime.now().strftime("%Y%m%d")}.json"'},
    )


@router.get("/backup.zip")
def export_backup_zip(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    apps = db.query(Application).options(joinedload(Application.company)).all()
    resumes = db.query(Resume).all()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        data = {
            "exported_at": datetime.now().isoformat(),
            "applications": [
                {"id": a.id, "company": a.company.name if a.company else "", "job_title": a.job_title, "status": a.status, "applied_date": a.applied_date.isoformat()}
                for a in apps
            ],
            "resumes": [
                {"id": r.id, "name": r.name, "version": r.version, "stored_filename": r.stored_filename}
                for r in resumes
            ],
        }
        zf.writestr("database_export.json", json.dumps(data, indent=2))
        resume_dir = Path(settings.RESUME_STORAGE_DIR).resolve()
        if resume_dir.exists():
            for r in resumes:
                fp = resume_dir / r.stored_filename
                if fp.exists():
                    zf.write(fp, arcname=f"resumes/{r.stored_filename}")

    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="careertrack_backup_{datetime.now().strftime("%Y%m%d")}.zip"'},
    )
