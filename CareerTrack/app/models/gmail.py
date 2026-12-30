from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class GmailConnection(Base):
    __tablename__ = "gmail_connections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    google_email: Mapped[str] = mapped_column(String(255), nullable=False)
    encrypted_access_token: Mapped[str] = mapped_column(Text, nullable=False)
    encrypted_refresh_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_expiry: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    lookback_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_connected: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )


class EmailRecord(Base):
    __tablename__ = "email_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    gmail_message_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    gmail_thread_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    application_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("applications.id", ondelete="SET NULL"), nullable=True, index=True
    )
    sender: Mapped[str] = mapped_column(String(500), nullable=False)
    subject: Mapped[str] = mapped_column(String(500), nullable=False)
    snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    detected_category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    extracted_company: Mapped[str | None] = mapped_column(String(200), nullable=True)
    extracted_role: Mapped[str | None] = mapped_column(String(200), nullable=True)
    extracted_job_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    extracted_status: Mapped[str | None] = mapped_column(String(60), nullable=True)
    extracted_meeting_link: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    extracted_assessment_link: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    application: Mapped["Application | None"] = relationship(back_populates="emails")
    suggestion: Mapped["EmailSuggestion | None"] = relationship(
        back_populates="email_record", uselist=False, cascade="all, delete-orphan"
    )


class EmailSuggestion(Base):
    __tablename__ = "email_suggestions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email_record_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("email_records.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    suggested_application_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("applications.id", ondelete="SET NULL"), nullable=True
    )
    suggestion_type: Mapped[str] = mapped_column(String(30), nullable=False)  # update_status | create_application
    suggested_company: Mapped[str | None] = mapped_column(String(200), nullable=True)
    suggested_role: Mapped[str | None] = mapped_column(String(200), nullable=True)
    suggested_status: Mapped[str | None] = mapped_column(String(60), nullable=True)
    confidence_score: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False, index=True)  # pending | approved | ignored
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    email_record: Mapped["EmailRecord"] = relationship(back_populates="suggestion")
