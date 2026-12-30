from datetime import date, datetime
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        Index("ix_applications_status_applied", "status", "applied_date"),
        Index("ix_applications_company_title", "company_id", "job_title"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    resume_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True, index=True
    )

    # Job information
    job_title: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    job_id_code: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    job_category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    job_type: Mapped[str] = mapped_column(String(50), default="Full-time", nullable=False)
    work_mode: Mapped[str] = mapped_column(String(50), default="Work From Office", nullable=False)
    job_location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    salary_stipend: Mapped[str | None] = mapped_column(String(150), nullable=True)
    experience_required: Mapped[str | None] = mapped_column(String(120), nullable=True)
    eligible_graduation_year: Mapped[str | None] = mapped_column(String(20), nullable=True)
    required_skills: Mapped[str | None] = mapped_column(Text, nullable=True)
    job_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    responsibilities: Mapped[str | None] = mapped_column(Text, nullable=True)
    eligibility_requirements: Mapped[str | None] = mapped_column(Text, nullable=True)
    application_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    application_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Application tracking information
    applied_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    application_source: Mapped[str] = mapped_column(String(100), default="LinkedIn", nullable=False)
    cover_letter: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(60), default="Applied", nullable=False, index=True)
    confirmation_reference: Mapped[str | None] = mapped_column(String(200), nullable=True)
    recruiter_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    recruiter_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    recruiter_linkedin: Mapped[str | None] = mapped_column(String(500), nullable=True)
    priority: Mapped[str] = mapped_column(String(20), default="Medium", nullable=False)
    personal_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    follow_up_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    company: Mapped["Company"] = relationship(back_populates="applications")
    resume: Mapped["Resume | None"] = relationship(back_populates="applications")
    status_history: Mapped[list["ApplicationStatusHistory"]] = relationship(
        back_populates="application", cascade="all, delete-orphan", order_by="ApplicationStatusHistory.changed_at.desc()"
    )
    interviews: Mapped[list["Interview"]] = relationship(
        back_populates="application", cascade="all, delete-orphan", order_by="Interview.scheduled_date.asc()"
    )
    notes_list: Mapped[list["ApplicationNote"]] = relationship(
        back_populates="application", cascade="all, delete-orphan", order_by="ApplicationNote.created_at.desc()"
    )
    reminders: Mapped[list["Reminder"]] = relationship(
        back_populates="application", cascade="all, delete-orphan"
    )
    emails: Mapped[list["EmailRecord"]] = relationship(back_populates="application")


class ApplicationStatusHistory(Base):
    __tablename__ = "application_status_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_status: Mapped[str | None] = mapped_column(String(60), nullable=True)
    to_status: Mapped[str] = mapped_column(String(60), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False, index=True)

    application: Mapped["Application"] = relationship(back_populates="status_history")


class ApplicationNote(Base):
    __tablename__ = "application_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    application: Mapped["Application"] = relationship(back_populates="notes_list")
