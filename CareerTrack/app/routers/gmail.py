import re
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_user, verify_csrf
from app.models.application import Application, ApplicationStatusHistory
from app.models.company import Company
from app.models.gmail import EmailRecord, EmailSuggestion, GmailConnection
from app.models.user import User
from app.utils.helpers import log_activity, normalize_text
from app.utils.security import decrypt_secret, encrypt_secret

router = APIRouter(prefix="/api/gmail", tags=["Gmail Sync"])
settings = get_settings()

GMAIL_SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


def _classify_email_rule_based(subject: str, sender: str, snippet: str) -> tuple[str, str | None, float]:
    text = f"{subject} {snippet}".lower()
    if any(k in text for k in ["offer letter", "pleased to offer", "job offer"]):
        return "Offer Letter", "Offer Received", 0.85
    if any(k in text for k in ["interview invitation", "schedule your interview", "interview scheduled", "google meet", "zoom.us", "teams.microsoft"]):
        return "Interview Invitation", "Interview Scheduled", 0.80
    if any(k in text for k in ["online assessment", "coding test", "hackerrank", "codility", "assessment link", "aptitude test"]):
        return "Online Assessment", "Assessment Scheduled", 0.80
    if any(k in text for k in ["shortlisted", "moving forward", "next round"]):
        return "Shortlisted", "Shortlisted", 0.75
    if any(k in text for k in ["unfortunately", "not moving forward", "regret to inform", "other candidates", "not selected"]):
        return "Rejection", "Rejected", 0.75
    if any(k in text for k in ["thank you for applying", "application received", "we received your application"]):
        return "Application Acknowledgement", "Application Acknowledged", 0.80
    return "Recruitment Update", None, 0.45


@router.get("/status")
def get_gmail_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conn = db.query(GmailConnection).filter(GmailConnection.user_id == user.id).first()
    configured = bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)
    pending_suggestions = (
        db.query(EmailSuggestion)
        .filter(EmailSuggestion.status == "pending")
        .order_by(EmailSuggestion.created_at.desc())
        .all()
    )
    return {
        "success": True,
        "data": {
            "oauth_configured": configured,
            "is_connected": bool(conn and conn.is_connected),
            "google_email": conn.google_email if conn else None,
            "lookback_days": conn.lookback_days if conn else 30,
            "last_synced_at": conn.last_synced_at.isoformat() if conn and conn.last_synced_at else None,
            "pending_suggestions": [
                {
                    "id": s.id,
                    "suggestion_type": s.suggestion_type,
                    "suggested_application_id": s.suggested_application_id,
                    "suggested_company": s.suggested_company,
                    "suggested_role": s.suggested_role,
                    "suggested_status": s.suggested_status,
                    "confidence_score": s.confidence_score,
                    "email": {
                        "subject": s.email_record.subject,
                        "sender": s.email_record.sender,
                        "snippet": s.email_record.snippet,
                        "received_at": s.email_record.received_at.isoformat(),
                    } if s.email_record else None,
                }
                for s in pending_suggestions
            ],
        },
    }


@router.get("/connect")
def connect_gmail(user: User = Depends(get_current_user)):
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise HTTPException(
            status_code=400,
            detail="Google OAuth is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env.",
        )
    from google_auth_oauthlib.flow import Flow

    client_config = {
        "web": {
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [settings.GOOGLE_REDIRECT_URI],
        }
    }
    flow = Flow.from_client_config(client_config, scopes=GMAIL_SCOPES, redirect_uri=settings.GOOGLE_REDIRECT_URI)
    auth_url, _ = flow.authorization_url(access_type="offline", include_granted_scopes="true", prompt="consent")
    return {"success": True, "data": {"auth_url": auth_url}}


@router.get("/callback")
def gmail_callback(code: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise HTTPException(status_code=400, detail="Google OAuth not configured")
    from google_auth_oauthlib.flow import Flow
    from googleapiclient.discovery import build

    client_config = {
        "web": {
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [settings.GOOGLE_REDIRECT_URI],
        }
    }
    flow = Flow.from_client_config(client_config, scopes=GMAIL_SCOPES, redirect_uri=settings.GOOGLE_REDIRECT_URI)
    flow.fetch_token(code=code)
    creds = flow.credentials

    service = build("gmail", "v1", credentials=creds)
    profile = service.users().getProfile(userId="me").execute()
    google_email = profile.get("emailAddress", "unknown@gmail.com")

    conn = db.query(GmailConnection).filter(GmailConnection.user_id == user.id).first()
    if not conn:
        conn = GmailConnection(
            user_id=user.id,
            google_email=google_email,
            encrypted_access_token=encrypt_secret(creds.token),
            encrypted_refresh_token=encrypt_secret(creds.refresh_token) if creds.refresh_token else None,
            token_expiry=creds.expiry,
            is_connected=True,
        )
        db.add(conn)
    else:
        conn.google_email = google_email
        conn.encrypted_access_token = encrypt_secret(creds.token)
        if creds.refresh_token:
            conn.encrypted_refresh_token = encrypt_secret(creds.refresh_token)
        conn.token_expiry = creds.expiry
        conn.is_connected = True

    log_activity(db, "gmail_connect", "gmail", f"Connected Gmail ({google_email})")
    db.commit()
    return RedirectResponse(url="/gmail-sync?connected=1")


@router.post("/sync", dependencies=[Depends(verify_csrf)])
def sync_gmail(
    lookback_days: int = Query(30, ge=1, le=180),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = db.query(GmailConnection).filter(GmailConnection.user_id == user.id, GmailConnection.is_connected.is_(True)).first()
    if not conn:
        raise HTTPException(status_code=400, detail="Gmail is not connected.")

    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request as GoogleRequest
    from googleapiclient.discovery import build

    creds = Credentials(
        token=decrypt_secret(conn.encrypted_access_token),
        refresh_token=decrypt_secret(conn.encrypted_refresh_token) if conn.encrypted_refresh_token else None,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        scopes=GMAIL_SCOPES,
    )
    if creds.expired and creds.refresh_token:
        creds.refresh(GoogleRequest())
        conn.encrypted_access_token = encrypt_secret(creds.token)

    service = build("gmail", "v1", credentials=creds)
    after_date = (datetime.now(timezone.utc) - timedelta(days=lookback_days)).strftime("%Y/%m/%d")
    query = f"after:{after_date} (application OR interview OR assessment OR shortlisted OR offer OR recruiter)"
    res = service.users().messages().list(userId="me", q=query, maxResults=25).execute()
    messages = res.get("messages", [])

    apps = db.query(Application).filter(Application.is_archived.is_(False)).all()
    new_count = 0

    for m in messages:
        msg_id = m["id"]
        if db.query(EmailRecord).filter(EmailRecord.gmail_message_id == msg_id).first():
            continue
        full = service.users().messages().get(userId="me", id=msg_id, format="metadata", metadataHeaders=["Subject", "From", "Date"]).execute()
        headers = {h["name"]: h["value"] for h in full.get("payload", {}).get("headers", [])}
        subject = headers.get("Subject", "(No Subject)")
        sender = headers.get("From", "")
        snippet = full.get("snippet", "")

        cat, suggested_status, conf = _classify_email_rule_based(subject, sender, snippet)
        rec = EmailRecord(
            gmail_message_id=msg_id,
            gmail_thread_id=full.get("threadId"),
            sender=sender[:500],
            subject=subject[:500],
            snippet=snippet,
            received_at=datetime.now(timezone.utc),
            detected_category=cat,
            extracted_status=suggested_status,
        )
        db.add(rec)
        db.flush()

        # Simple matching against existing applications
        matched_app = None
        subj_norm = normalize_text(subject)
        for a in apps:
            if a.company and normalize_text(a.company.name) in subj_norm:
                matched_app = a
                break

        db.add(
            EmailSuggestion(
                email_record_id=rec.id,
                suggested_application_id=matched_app.id if matched_app else None,
                suggestion_type="update_status" if matched_app else "create_application",
                suggested_company=matched_app.company.name if matched_app and matched_app.company else None,
                suggested_role=matched_app.job_title if matched_app else None,
                suggested_status=suggested_status or "Applied",
                confidence_score=conf,
                status="pending",
            )
        )
        new_count += 1

    conn.lookback_days = lookback_days
    conn.last_synced_at = datetime.now(timezone.utc)
    db.commit()
    return {"success": True, "message": f"Synced {new_count} new recruitment email(s)."}


@router.post("/suggestions/{suggestion_id}/approve", dependencies=[Depends(verify_csrf)])
def approve_suggestion(suggestion_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.query(EmailSuggestion).filter(EmailSuggestion.id == suggestion_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Suggestion not found")
    if s.suggested_application_id and s.suggested_status:
        app = db.query(Application).filter(Application.id == s.suggested_application_id).first()
        if app and app.status != s.suggested_status:
            old = app.status
            app.status = s.suggested_status
            db.add(ApplicationStatusHistory(application_id=app.id, from_status=old, to_status=s.suggested_status, notes="Approved from Gmail Sync"))
    s.status = "approved"
    s.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    return {"success": True, "message": "Suggestion approved"}


@router.post("/suggestions/{suggestion_id}/ignore", dependencies=[Depends(verify_csrf)])
def ignore_suggestion(suggestion_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.query(EmailSuggestion).filter(EmailSuggestion.id == suggestion_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Suggestion not found")
    s.status = "ignored"
    s.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    return {"success": True, "message": "Suggestion ignored"}


@router.post("/disconnect", dependencies=[Depends(verify_csrf)])
def disconnect_gmail(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conn = db.query(GmailConnection).filter(GmailConnection.user_id == user.id).first()
    if conn:
        conn.is_connected = False
        conn.encrypted_access_token = ""
        conn.encrypted_refresh_token = None
        db.commit()
    return {"success": True, "message": "Gmail disconnected"}
