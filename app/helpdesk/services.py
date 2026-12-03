"""Бізнес-логіка: робота із заявками."""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from . import metrics
from .models import ALLOWED_TRANSITIONS, OPEN_STATUSES, Comment, Status, Ticket, utcnow
from .schemas import CommentCreate, Stats, TicketCreate, TicketUpdate


class NotFoundError(Exception):
    pass


class TransitionError(Exception):
    pass


def create_ticket(session: Session, data: TicketCreate) -> Ticket:
    ticket = Ticket(
        title=data.title,
        description=data.description,
        requester=data.requester,
        category=data.category.value,
        priority=data.priority.value,
        status=Status.new.value,
    )
    session.add(ticket)
    session.commit()
    session.refresh(ticket)
    metrics.TICKETS_CREATED.labels(ticket.priority, ticket.category).inc()
    return ticket


def list_tickets(
    session: Session,
    status: str | None = None,
    priority: str | None = None,
    category: str | None = None,
    q: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Ticket]:
    stmt = select(Ticket)
    if status == "open":
        stmt = stmt.where(Ticket.status.in_(OPEN_STATUSES))
    elif status:
        stmt = stmt.where(Ticket.status == status)
    if priority:
        stmt = stmt.where(Ticket.priority == priority)
    if category:
        stmt = stmt.where(Ticket.category == category)
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Ticket.title.ilike(pattern),
                Ticket.description.ilike(pattern),
                Ticket.requester.ilike(pattern),
            )
        )
    stmt = stmt.order_by(Ticket.created_at.desc(), Ticket.id.desc()).limit(limit).offset(offset)
    return list(session.scalars(stmt).all())


def get_ticket(session: Session, ticket_id: int) -> Ticket:
    ticket = session.scalars(
        select(Ticket).options(selectinload(Ticket.comments)).where(Ticket.id == ticket_id)
    ).first()
    if ticket is None:
        raise NotFoundError(f"Заявку #{ticket_id} не знайдено")
    return ticket


def change_status(session: Session, ticket: Ticket, new_status: str) -> Ticket:
    old_status = ticket.status
    if new_status == old_status:
        return ticket
    if new_status not in ALLOWED_TRANSITIONS.get(old_status, set()):
        raise TransitionError(f"Недопустимий перехід статусу: {old_status} → {new_status}")
    ticket.status = new_status
    if new_status == Status.resolved.value:
        ticket.resolved_at = utcnow()
    elif new_status in OPEN_STATUSES:
        ticket.resolved_at = None
    session.commit()
    metrics.STATUS_CHANGES.labels(old_status, new_status).inc()
    return ticket


def update_ticket(session: Session, ticket_id: int, data: TicketUpdate) -> Ticket:
    ticket = get_ticket(session, ticket_id)
    if data.priority is not None:
        ticket.priority = data.priority.value
    if data.assignee is not None:
        ticket.assignee = data.assignee.strip() or None
    session.commit()
    if data.status is not None:
        change_status(session, ticket, data.status.value)
    session.refresh(ticket)
    return ticket


def delete_ticket(session: Session, ticket_id: int) -> None:
    ticket = get_ticket(session, ticket_id)
    session.delete(ticket)
    session.commit()


def add_comment(session: Session, ticket_id: int, data: CommentCreate) -> Comment:
    ticket = get_ticket(session, ticket_id)
    comment = Comment(ticket_id=ticket.id, author=data.author.strip(), body=data.body.strip())
    session.add(comment)
    session.commit()
    session.refresh(comment)
    metrics.COMMENTS_ADDED.inc()
    return comment


def get_stats(session: Session) -> Stats:
    def grouped(column) -> dict[str, int]:
        return {key: count for key, count in session.execute(select(column, func.count()).group_by(column))}

    by_status = grouped(Ticket.status)
    # Читаємо «сирі» стовпці, а не ORM-об'єкти: інакше SQLAlchemy поверне з identity map
    # застарілі екземпляри (resolved_at = None), якщо заявку щойно вирішив інший запит (баг v1.1.0).
    rows = session.execute(
        select(Ticket.created_at, Ticket.resolved_at).where(Ticket.resolved_at.is_not(None))
    ).all()
    durations = [(resolved - created).total_seconds() / 3600 for created, resolved in rows]
    open_tickets = session.scalars(select(Ticket).where(Ticket.status.in_(OPEN_STATUSES))).all()
    return Stats(
        total=sum(by_status.values()),
        open=len(open_tickets),
        overdue=sum(1 for t in open_tickets if t.is_overdue),
        by_status=by_status,
        by_priority=grouped(Ticket.priority),
        by_category=grouped(Ticket.category),
        avg_resolution_hours=round(sum(durations) / len(durations), 2) if durations else None,
    )
