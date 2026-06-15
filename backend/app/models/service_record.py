from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ServiceRecord(Base):
    __tablename__ = "service_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    service_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    user_message_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    assistant_message_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    robot_id: Mapped[str] = mapped_column(String(120), default="", nullable=False, index=True)
    robot_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    user_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    user_type: Mapped[str] = mapped_column(String(30), default="guest", nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())
