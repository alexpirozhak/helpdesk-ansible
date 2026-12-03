"""Доменна модель: заявки (tickets) та коментарі до них."""

from __future__ import annotations

import enum
from datetime import datetime, timedelta, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Priority(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class Status(str, enum.Enum):
    new = "new"
    in_progress = "in_progress"
    resolved = "resolved"
    closed = "closed"


class Category(str, enum.Enum):
    hardware = "hardware"
    software = "software"
    network = "network"
    access = "access"
    other = "other"


PRIORITY_LABELS = {
    "low": "Низький",
    "medium": "Середній",
    "high": "Високий",
    "critical": "Критичний",
}
STATUS_LABELS = {
    "new": "Нова",
    "in_progress": "В роботі",
    "resolved": "Вирішена",
    "closed": "Закрита",
}
CATEGORY_LABELS = {
    "hardware": "Обладнання",
    "software": "Програмне забезпечення",
    "network": "Мережа",
    "access": "Доступи та облікові записи",
    "other": "Інше",
}

# Нормативний час реакції (SLA) у годинах залежно від пріоритету
SLA_HOURS = {"low": 72, "medium": 24, "high": 8, "critical": 4}

# Дозволені переходи між статусами (скінченний автомат життєвого циклу заявки)
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "new": {"in_progress", "closed"},
    "in_progress": {"resolved", "new"},
    "resolved": {"closed", "in_progress"},
    "closed": {"in_progress"},
}
OPEN_STATUSES = ("new", "in_progress")


class Ticket(Base):
    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    requester: Mapped[str] = mapped_column(String(100))
    assignee: Mapped[str | None] = mapped_column(String(100), nullable=True)
    category: Mapped[str] = mapped_column(String(30), default=Category.other.value)
    priority: Mapped[str] = mapped_column(String(20), default=Priority.medium.value, index=True)
    status: Mapped[str] = mapped_column(String(20), default=Status.new.value, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    comments: Mapped[list[Comment]] = relationship(
        back_populates="ticket", cascade="all, delete-orphan", order_by="Comment.created_at"
    )

    @property
    def sla_deadline(self) -> datetime:
        created = self.created_at
        if created.tzinfo is None:  # SQLite не зберігає часовий пояс
            created = created.replace(tzinfo=timezone.utc)
        return created + timedelta(hours=SLA_HOURS.get(self.priority, 24))

    @property
    def is_overdue(self) -> bool:
        return self.status in OPEN_STATUSES and utcnow() > self.sla_deadline


class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), index=True)
    author: Mapped[str] = mapped_column(String(100))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    ticket: Mapped[Ticket] = relationship(back_populates="comments")
