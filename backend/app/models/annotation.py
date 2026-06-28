from sqlalchemy import Boolean, DateTime, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Annotation(Base):
    __tablename__ = "annotations"
    __table_args__ = (
        UniqueConstraint("service_record_id", "mode", "task_id", name="uq_annotations_record_mode_task"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    service_record_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    service_id: Mapped[str] = mapped_column(String(80), nullable=False)
    user_message_id: Mapped[str] = mapped_column(String(120), nullable=False)
    assistant_message_id: Mapped[str] = mapped_column(String(120), nullable=False)
    user_id: Mapped[str] = mapped_column(String(120), nullable=False)
    user_type: Mapped[str] = mapped_column(String(30), default="guest", nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    mode: Mapped[str] = mapped_column(String(30), default="manual", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    correct_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    recommended_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    annotated_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AnnotationTask(Base):
    __tablename__ = "annotation_tasks"
    __table_args__ = (
        UniqueConstraint("mode", "task_key", name="uq_annotation_tasks_mode_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    task_key: Mapped[str] = mapped_column(String(120), nullable=False)
    mode: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="done", nullable=False)
    total_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AutoAnnotationSetting(Base):
    __tablename__ = "auto_annotation_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    running: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    schedule_time: Mapped[str] = mapped_column(String(8), default="02:00", nullable=False)
    limit: Mapped[int] = mapped_column(Integer, default=200, nullable=False)
    recent_hours: Mapped[int] = mapped_column(Integer, default=24, nullable=False)
    robot_id: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    user_type: Mapped[str] = mapped_column(String(30), default="", nullable=False)
    model_mode: Mapped[str] = mapped_column(String(30), default="system", nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    api_base_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    api_key: Mapped[str] = mapped_column(Text, default="", nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    last_run_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_task_id: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    last_result: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False, server_default="{}")
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
