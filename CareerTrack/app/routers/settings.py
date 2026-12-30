from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, verify_csrf
from app.models.user import ApplicationGoal, User, UserSettings
from app.schemas.common import GoalsUpdateRequest, SettingsUpdateRequest

router = APIRouter(prefix="/api/settings", tags=["Settings"])


@router.get("")
def get_settings_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.query(UserSettings).filter(UserSettings.user_id == user.id).first()
    g = db.query(ApplicationGoal).filter(ApplicationGoal.user_id == user.id).first()
    return {
        "success": True,
        "data": {
            "settings": {
                "timezone": s.timezone if s else "Asia/Kolkata",
                "theme": s.theme if s else "light",
                "default_currency": s.default_currency if s else "INR",
                "follow_up_days_default": s.follow_up_days_default if s else 7,
                "email_notifications_enabled": s.email_notifications_enabled if s else False,
                "ai_features_enabled": s.ai_features_enabled if s else True,
                "gemini_model": s.gemini_model if s else "gemini-2.5-flash",
            },
            "goals": {
                "daily_target": g.daily_target if g else 3,
                "weekly_target": g.weekly_target if g else 15,
                "monthly_target": g.monthly_target if g else 60,
            },
        },
    }


@router.patch("", dependencies=[Depends(verify_csrf)])
def update_settings(payload: SettingsUpdateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.query(UserSettings).filter(UserSettings.user_id == user.id).first()
    if not s:
        s = UserSettings(user_id=user.id)
        db.add(s)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(s, k, v)
    db.commit()
    return {"success": True, "message": "Settings updated"}


@router.patch("/goals", dependencies=[Depends(verify_csrf)])
def update_goals(payload: GoalsUpdateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    g = db.query(ApplicationGoal).filter(ApplicationGoal.user_id == user.id).first()
    if not g:
        g = ApplicationGoal(user_id=user.id)
        db.add(g)
    g.daily_target = payload.daily_target
    g.weekly_target = payload.weekly_target
    g.monthly_target = payload.monthly_target
    db.commit()
    return {"success": True, "message": "Application goals updated"}
