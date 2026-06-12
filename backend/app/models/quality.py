from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class MessageQualityFeedback(Base):
    __tablename__ = "message_quality_feedbacks"
    __table_args__ = (
        UniqueConstraint(
            "robot_id",
            "service_id",
            "assistant_message_id",
            name="uq_quality_feedback_message",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    robot_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    robot_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    service_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    assistant_message_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    feedback_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(120), default="", nullable=False, index=True)
    user_type: Mapped[str] = mapped_column(String(30), default="guest", nullable=False)
    question: Mapped[str] = mapped_column(Text, default="", nullable=False)
    answer: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
