from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_user, verify_csrf
from app.models.application import Application
from app.models.resume import Resume
from app.models.user import User

router = APIRouter(prefix="/api/ai", tags=["AI Career Assistant"])
settings = get_settings()


class JDExtractRequest(BaseModel):
    job_description: str


class ResumeMatchRequest(BaseModel):
    job_description: str


class InterviewPrepRequest(BaseModel):
    role: str
    company: str | None = None
    skills: str | None = None


class FollowUpRequest(BaseModel):
    message_type: str
    company_name: str
    job_title: str
    recruiter_name: str | None = None
    context: str | None = None


def _call_gemini(prompt: str) -> str:
    if not settings.GEMINI_API_KEY:
        raise HTTPException(
            status_code=400,
            detail="Gemini API key is not configured. Add GEMINI_API_KEY in .env to enable AI features.",
        )
    try:
        from google import genai

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt,
        )
        return response.text or ""
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gemini API error: {exc}")


@router.get("/status")
def ai_status(user: User = Depends(get_current_user)):
    return {
        "success": True,
        "data": {
            "configured": bool(settings.GEMINI_API_KEY),
            "model": settings.GEMINI_MODEL,
        },
    }


@router.post("/extract-jd", dependencies=[Depends(verify_csrf)])
def extract_jd(payload: JDExtractRequest, user: User = Depends(get_current_user)):
    prompt = (
        "Extract structured job details from the following job description. "
        "Return a concise JSON object with keys: company, job_title, required_skills, "
        "experience, eligibility, job_location, responsibilities, application_deadline.\n\n"
        f"{payload.job_description[:6000]}"
    )
    result = _call_gemini(prompt)
    return {"success": True, "data": {"raw_text": result}}


@router.post("/match-resume", dependencies=[Depends(verify_csrf)])
def match_resume(
    payload: ResumeMatchRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    resumes = db.query(Resume).filter(Resume.is_archived.is_(False)).all()
    if not resumes:
        raise HTTPException(status_code=400, detail="No resumes found in Resume Vault.")
    resume_list = "\n".join(
        f"- ID {r.id}: {r.name} ({r.version}), Target: {r.target_role}, Skills: {r.skills_tags}"
        for r in resumes
    )
    prompt = (
        "Compare the following resumes against the job description. "
        "Recommend the best resume, list relevant skills, missing skills, keyword alignment, and improvement suggestions. "
        "Note: Do not present this as a guaranteed ATS score.\n\n"
        f"Resumes:\n{resume_list}\n\nJob Description:\n{payload.job_description[:5000]}"
    )
    result = _call_gemini(prompt)
    return {"success": True, "data": {"analysis": result}}


@router.post("/interview-prep", dependencies=[Depends(verify_csrf)])
def interview_prep(payload: InterviewPrepRequest, user: User = Depends(get_current_user)):
    prompt = (
        f"Generate interview preparation material for a final-year engineering student applying for "
        f"'{payload.role}' at '{payload.company or 'a tech company'}'. "
        f"Skills: {payload.skills or 'General software engineering'}. "
        "Include: 1) Technical questions, 2) HR questions, 3) Project-related questions, 4) Key concepts, 5) Preparation checklist."
    )
    result = _call_gemini(prompt)
    return {"success": True, "data": {"prep": result}}


@router.post("/followup-generator", dependencies=[Depends(verify_csrf)])
def followup_generator(payload: FollowUpRequest, user: User = Depends(get_current_user)):
    prompt = (
        f"Draft a polite, professional {payload.message_type} email/message for a job application. "
        f"Company: {payload.company_name}, Role: {payload.job_title}, "
        f"Recruiter: {payload.recruiter_name or 'Hiring Team'}. Context: {payload.context or 'Standard follow-up'}."
    )
    result = _call_gemini(prompt)
    return {"success": True, "data": {"draft": result}}


@router.post("/career-insights", dependencies=[Depends(verify_csrf)])
def career_insights(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    apps = (
        db.query(Application)
        .options(joinedload(Application.company), joinedload(Application.resume))
        .filter(Application.is_archived.is_(False))
        .all()
    )
    if not apps:
        return {"success": True, "data": {"insights": "Add some job applications first to generate career insights."}}
    summary = "\n".join(
        f"- {a.company.name if a.company else 'Unknown'} | {a.job_title} | {a.status} | Resume: {a.resume.name if a.resume else 'None'}"
        for a in apps[:50]
    )
    prompt = (
        "Analyze these job application records for a final-year engineering student. "
        "Clearly separate observed statistics from AI-generated suggestions. "
        "Identify roles receiving more responses, resume performance patterns, and suggested priorities.\n\n"
        f"{summary}"
    )
    result = _call_gemini(prompt)
    return {"success": True, "data": {"insights": result}}
