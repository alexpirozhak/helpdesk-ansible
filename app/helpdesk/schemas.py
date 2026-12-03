"""Схеми валідації та серіалізації даних (Pydantic v2)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .models import Category, Priority, Status


class TicketCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=5000)
    requester: str = Field(min_length=2, max_length=100)
    category: Category = Category.other
    priority: Priority = Priority.medium

    @field_validator("title", "requester", "description")
    @classmethod
    def strip(cls, value: str) -> str:
        return value.strip()


class TicketUpdate(BaseModel):
    status: Status | None = None
    priority: Priority | None = None
    assignee: str | None = Field(default=None, max_length=100)


class CommentCreate(BaseModel):
    author: str = Field(min_length=2, max_length=100)
    body: str = Field(min_length=1, max_length=5000)


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    author: str
    body: str
    created_at: datetime


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    requester: str
    assignee: str | None
    category: str
    priority: str
    status: str
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
    is_overdue: bool


class TicketDetail(TicketOut):
    comments: list[CommentOut] = []


class Stats(BaseModel):
    total: int
    open: int
    overdue: int
    by_status: dict[str, int]
    by_priority: dict[str, int]
    by_category: dict[str, int]
    avg_resolution_hours: float | None = None
