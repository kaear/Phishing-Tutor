"""The three database tables. No names, emails or IP addresses are stored."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


class PlaySession(Base):
    """One playthrough by one anonymous player."""
    __tablename__ = "play_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    first_form: Mapped[str] = mapped_column(String(1))  # "A" or "B": which quiz comes first
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    quiz_answers: Mapped[list["QuizAnswer"]] = relationship(cascade="all, delete-orphan")
    email_answers: Mapped[list["EmailAnswer"]] = relationship(cascade="all, delete-orphan")

    __table_args__ = (CheckConstraint("first_form IN ('A', 'B')", name="ck_first_form"),)


class QuizAnswer(Base):
    """One answer to one quiz question, before or after training."""
    __tablename__ = "quiz_answers"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("play_sessions.id", ondelete="CASCADE"), index=True)
    phase: Mapped[str] = mapped_column(String(4))  # "pre" or "post"
    question_index: Mapped[int]
    skill: Mapped[str] = mapped_column(String(20))
    choice: Mapped[int]
    is_correct: Mapped[bool]

    __table_args__ = (
        UniqueConstraint("session_id", "phase", "question_index", name="uq_quiz_answer"),
        CheckConstraint("phase IN ('pre', 'post')", name="ck_phase"),
    )


class EmailAnswer(Base):
    """One verdict and explanation, plus the feedback the player got."""
    __tablename__ = "email_answers"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("play_sessions.id", ondelete="CASCADE"), index=True)
    email_id: Mapped[int]
    said_phishing: Mapped[bool]
    explanation: Mapped[str] = mapped_column(Text)
    is_correct: Mapped[bool]
    clues_found: Mapped[list[int]] = mapped_column(JSON)
    mistake_type: Mapped[str] = mapped_column(String(30), index=True)
    feedback: Mapped[str] = mapped_column(Text)
    feedback_source: Mapped[str] = mapped_column(String(10))  # "ai" or "keyword"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)

    __table_args__ = (UniqueConstraint("session_id", "email_id", name="uq_email_answer"),)
