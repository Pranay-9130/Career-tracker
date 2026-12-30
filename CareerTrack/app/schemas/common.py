from datetime import date, datetime
from typing import Any, Generic, TypeVar
from pydantic import BaseModel

T = TypeVar("T")


class APIResponse(BaseModel):
    success: bool = True
    message: str = "OK"
    data: Any = None


class PaginatedResponse(BaseModel):
    items: list[Any]
    total: int
    page: int
    page_size: int
    total_pages: int


class LoginRequest(BaseModel):
    email: str
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class GoalsUpdateRequest(BaseModel):
    daily_target: int
    weekly_target: int
    monthly_target: int


class SettingsUpdateRequest(BaseModel):
    timezone: str | None = None
    theme: str | None = None
    default_currency: str | None = None
    follow_up_days_default: int | None = None
    email_notifications_enabled: bool | None = None
    ai_features_enabled: bool | None = None
    gemini_model: str | None = None
