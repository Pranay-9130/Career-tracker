import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_user, verify_csrf
from app.models.application import Application
from app.models.resume import Resume
from app.models.user import User
from app.utils.constants import INTERVIEW_STAGE_STATUSES, OFFER_STATUSES, SHORTLISTED_OR_BEYOND_STATUSES
from app.utils.helpers import log_activity, validate_resume_file

router = APIRouter(prefix="/api/resumes", tags=["Resumes"])
settings = get_settings()


def _get_storage_dir() -> Path:
    p = Path(settings.RESUME_STORAGE_DIR).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


@router.get("")
def list_resumes(
    archived: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    resumes = (
        db.query(Resume)
        .options(joinedload(Resume.applications))
        .filter(Resume.is_archived.is_(archived))
        .order_by(Resume.uploaded_at.desc())
        .all()
    )
    items = []
    for r in resumes:
        apps = [a for a in r.applications if not a.is_archived]
        total = len(apps)
        shortlisted = sum(1 for a in apps if a.status in SHORTLISTED_OR_BEYOND_STATUSES)
        interviews = sum(1 for a in apps if a.status in INTERVIEW_STAGE_STATUSES)
        offers = sum(1 for a in apps if a.status in OFFER_STATUSES)
        items.append({
            "id": r.id,
            "name": r.name,
            "version": r.version,
            "target_role": r.target_role,
            "category": r.category,
            "skills_tags": r.skills_tags,
            "description": r.description,
            "original_filename": r.original_filename,
            "content_type": r.content_type,
            "file_size_bytes": r.file_size_bytes,
            "is_archived": r.is_archived,
            "uploaded_at": r.uploaded_at.isoformat(),
            "stats": {
                "applications": total,
                "shortlisted": shortlisted,
                "interviews": interviews,
                "offers": offers,
                "shortlist_rate": round((shortlisted / total) * 100, 1) if total else 0.0,
            },
        })
    return {"success": True, "data": items}


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf)])
async def upload_resume(
    name: str = Form(...),
    version: str = Form(...),
    target_role: str | None = Form(default=None),
    category: str | None = Form(default=None),
    skills_tags: str | None = Form(default=None),
    description: str | None = Form(default=None),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = await file.read()
    ok, err = validate_resume_file(file.filename or "resume.pdf", file.content_type, data, settings.max_resume_bytes)
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)

    ext = Path(file.filename or "resume.pdf").suffix.lower()
    stored_filename = f"{uuid.uuid4().hex}{ext}"
    storage_dir = _get_storage_dir()
    dest = (storage_dir / stored_filename).resolve()
    if dest.parent != storage_dir:
        raise HTTPException(status_code=400, detail="Invalid file path")

    dest.write_bytes(data)

    resume = Resume(
        name=name.strip(),
        version=version.strip(),
        target_role=target_role,
        category=category,
        skills_tags=skills_tags,
        description=description,
        original_filename=Path(file.filename or "resume.pdf").name,
        stored_filename=stored_filename,
        content_type=file.content_type or "application/pdf",
        file_size_bytes=len(data),
    )
    db.add(resume)
    db.flush()
    log_activity(db, "upload_resume", "resume", f"Uploaded resume {resume.name} ({resume.version})", entity_id=resume.id)
    db.commit()
    db.refresh(resume)
    return {
        "success": True,
        "message": "Resume uploaded",
        "data": {"id": resume.id, "name": resume.name, "version": resume.version},
    }


@router.get("/{resume_id}/download")
def download_resume(
    resume_id: int,
    inline: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    storage_dir = _get_storage_dir()
    file_path = (storage_dir / resume.stored_filename).resolve()
    if file_path.parent != storage_dir or not file_path.exists():
        raise HTTPException(status_code=404, detail="Resume file not found on disk")

    disposition = "inline" if inline and resume.content_type == "application/pdf" else "attachment"
    return FileResponse(
        path=str(file_path),
        media_type=resume.content_type,
        filename=resume.original_filename,
        headers={"Content-Disposition": f'{disposition}; filename="{resume.original_filename}"'},
    )


@router.post("/{resume_id}/archive", dependencies=[Depends(verify_csrf)])
def archive_resume(resume_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    resume.is_archived = not resume.is_archived
    db.commit()
    return {"success": True, "message": "Resume archive status updated", "data": {"is_archived": resume.is_archived}}


@router.delete("/{resume_id}", dependencies=[Depends(verify_csrf)])
def delete_resume(resume_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    ref_count = db.query(Application).filter(Application.resume_id == resume_id).count()
    if ref_count > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot delete resume referenced by {ref_count} application(s). Archive it instead.",
        )
    storage_dir = _get_storage_dir()
    file_path = (storage_dir / resume.stored_filename).resolve()
    if file_path.parent == storage_dir and file_path.exists():
        file_path.unlink()
    db.delete(resume)
    db.commit()
    return {"success": True, "message": "Resume deleted"}
