from datetime import datetime, timezone
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_user, verify_csrf
from app.models.user import ApplicationGoal, User, UserSettings
from app.schemas.common import ChangePasswordRequest, LoginRequest
from pydantic import BaseModel


class SetupRequest(BaseModel):
    email: str
    full_name: str
    password: str
from app.utils.helpers import log_activity
from app.utils.security import (
    check_login_rate_limit,
    clear_login_attempts,
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_csrf_token,
    hash_password,
    record_failed_login,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
settings = get_settings()


def _set_auth_cookies(response: Response, user_id: int) -> str:
    access_token = create_access_token(user_id)
    refresh_token = create_refresh_token(user_id)
    csrf_token = generate_csrf_token()
    secure_cookie = settings.is_production

    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=secure_cookie,
        samesite="lax",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=secure_cookie,
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        path="/",
    )
    response.set_cookie(
        key="csrf_token",
        value=csrf_token,
        httponly=False,
        secure=secure_cookie,
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        path="/",
    )
    return csrf_token


@router.post("/register")
def register_account(payload: SetupRequest, response: Response, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid email address")
    if len(payload.password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 8 characters",
        )
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )
    user = User(
        email=email,
        full_name=payload.full_name.strip() or "CareerTrack User",
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()
    db.add(UserSettings(user_id=user.id, timezone=settings.TIMEZONE))
    db.add(ApplicationGoal(user_id=user.id))
    log_activity(db, "register", "user", f"Created account ({user.email})", entity_id=user.id)
    db.commit()
    csrf_token = _set_auth_cookies(response, user.id)
    return {"success": True, "message": "Account created", "data": {"csrf_token": csrf_token}}


@router.post("/setup")
def initial_setup(payload: SetupRequest, response: Response, db: Session = Depends(get_db)):
    if db.query(User).count() > 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Initial setup already completed. Public registration is disabled.",
        )
    email = payload.email.strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid email address")
    if len(payload.password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 8 characters",
        )
    user = User(
        email=email,
        full_name=payload.full_name.strip() or "CareerTrack User",
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()
    db.add(UserSettings(user_id=user.id, timezone=settings.TIMEZONE))
    db.add(ApplicationGoal(user_id=user.id))
    log_activity(db, "setup", "user", f"Created personal account ({user.email})", entity_id=user.id)
    db.commit()
    csrf_token = _set_auth_cookies(response, user.id)
    return {"success": True, "message": "Account created", "data": {"csrf_token": csrf_token}}


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    allowed, retry_after = check_login_rate_limit(client_ip)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many login attempts. Try again in {retry_after} seconds.",
        )

    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        record_failed_login(client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")

    clear_login_attempts(client_ip)
    user.last_login_at = datetime.now(timezone.utc)
    log_activity(db, "login", "user", f"Signed in as {user.email}", entity_id=user.id)
    db.commit()

    csrf_token = _set_auth_cookies(response, user.id)
    return {
        "success": True,
        "message": "Login successful",
        "data": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "csrf_token": csrf_token,
        },
    }


@router.post("/refresh")
def refresh_session(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    if not refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing refresh token")
    payload = decode_token(refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    user_id = int(payload["sub"])
    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    csrf_token = _set_auth_cookies(response, user.id)
    return {"success": True, "message": "Session refreshed", "data": {"csrf_token": csrf_token}}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("access_token", path="/")
    response.delete_cookie("refresh_token", path="/")
    response.delete_cookie("csrf_token", path="/")
    return {"success": True, "message": "Logged out"}


@router.get("/me")
def get_me(user: User = Depends(get_current_user)):
    return {
        "success": True,
        "data": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "last_login_at": user.last_login_at,
        },
    }


@router.post("/change-password", dependencies=[Depends(verify_csrf)])
def change_password(
    payload: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    if len(payload.new_password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be at least 8 characters",
        )
    user.password_hash = hash_password(payload.new_password)
    log_activity(db, "change_password", "user", "Updated account password", entity_id=user.id)
    db.commit()
    return {"success": True, "message": "Password updated successfully"}
