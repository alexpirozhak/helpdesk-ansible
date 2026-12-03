"""REST API (JSON) інформаційної системи."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from . import services
from .deps import get_session
from .models import Category, Priority, Status
from .schemas import CommentCreate, CommentOut, Stats, TicketCreate, TicketDetail, TicketOut, TicketUpdate

router = APIRouter(prefix="/api", tags=["tickets"])


@router.get("/tickets", response_model=list[TicketOut])
def list_tickets(
    status: Status | None = None,
    priority: Priority | None = None,
    category: Category | None = None,
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    return services.list_tickets(
        session,
        status=status.value if status else None,
        priority=priority.value if priority else None,
        category=category.value if category else None,
        q=q,
        limit=limit,
        offset=offset,
    )


@router.post("/tickets", response_model=TicketOut, status_code=201)
def create_ticket(data: TicketCreate, session: Session = Depends(get_session)):
    return services.create_ticket(session, data)


@router.get("/tickets/{ticket_id}", response_model=TicketDetail)
def get_ticket(ticket_id: int, session: Session = Depends(get_session)):
    try:
        return services.get_ticket(session, ticket_id)
    except services.NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/tickets/{ticket_id}", response_model=TicketOut)
def update_ticket(ticket_id: int, data: TicketUpdate, session: Session = Depends(get_session)):
    try:
        return services.update_ticket(session, ticket_id, data)
    except services.NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except services.TransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.delete("/tickets/{ticket_id}", status_code=204)
def delete_ticket(ticket_id: int, session: Session = Depends(get_session)):
    try:
        services.delete_ticket(session, ticket_id)
    except services.NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(status_code=204)


@router.post("/tickets/{ticket_id}/comments", response_model=CommentOut, status_code=201)
def add_comment(ticket_id: int, data: CommentCreate, session: Session = Depends(get_session)):
    try:
        return services.add_comment(session, ticket_id, data)
    except services.NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/stats", response_model=Stats)
def stats(session: Session = Depends(get_session)):
    return services.get_stats(session)
