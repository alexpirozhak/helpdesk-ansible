"""Веб-інтерфейс (HTML, шаблони Jinja2)."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy.orm import Session

from . import services
from .deps import get_session
from .models import (
    ALLOWED_TRANSITIONS,
    CATEGORY_LABELS,
    PRIORITY_LABELS,
    SLA_HOURS,
    STATUS_LABELS,
)
from .schemas import CommentCreate, TicketCreate, TicketUpdate

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
templates.env.globals.update(
    PRIORITY_LABELS=PRIORITY_LABELS,
    STATUS_LABELS=STATUS_LABELS,
    CATEGORY_LABELS=CATEGORY_LABELS,
    SLA_HOURS=SLA_HOURS,
)
templates.env.filters["dt"] = lambda value: value.strftime("%d.%m.%Y %H:%M") if value else "—"

router = APIRouter(include_in_schema=False)


def render(request: Request, name: str, status_code: int = 200, **context) -> HTMLResponse:
    context["settings"] = request.app.state.settings
    return templates.TemplateResponse(request, name, context, status_code=status_code)


@router.get("/", response_class=HTMLResponse)
def index(
    request: Request,
    status: str | None = None,
    priority: str | None = None,
    category: str | None = None,
    q: str | None = None,
    session: Session = Depends(get_session),
):
    status = status if status in (*STATUS_LABELS, "open") else None
    priority = priority if priority in PRIORITY_LABELS else None
    category = category if category in CATEGORY_LABELS else None
    tickets = services.list_tickets(
        session, status=status, priority=priority, category=category, q=q, limit=200
    )
    stats = services.get_stats(session)
    filters = {"status": status or "", "priority": priority or "", "category": category or "", "q": q or ""}
    return render(request, "index.html", tickets=tickets, stats=stats, filters=filters)


@router.get("/tickets/new", response_class=HTMLResponse)
def new_ticket_form(request: Request):
    return render(request, "ticket_form.html", errors=[], form={})


@router.post("/tickets", response_class=HTMLResponse)
def create_ticket(
    request: Request,
    title: str = Form(""),
    description: str = Form(""),
    requester: str = Form(""),
    category: str = Form("other"),
    priority: str = Form("medium"),
    session: Session = Depends(get_session),
):
    form = {
        "title": title,
        "description": description,
        "requester": requester,
        "category": category,
        "priority": priority,
    }
    try:
        data = TicketCreate(**form)
    except ValidationError as exc:
        errors = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]
        return render(request, "ticket_form.html", status_code=422, errors=errors, form=form)
    ticket = services.create_ticket(session, data)
    return RedirectResponse(f"/tickets/{ticket.id}?msg=" + quote("Заявку створено"), status_code=303)


@router.get("/tickets/{ticket_id}", response_class=HTMLResponse)
def ticket_detail(
    request: Request,
    ticket_id: int,
    msg: str | None = None,
    error: str | None = None,
    session: Session = Depends(get_session),
):
    try:
        ticket = services.get_ticket(session, ticket_id)
    except services.NotFoundError as exc:
        return render(request, "error.html", status_code=404, message=str(exc))
    transitions = sorted(ALLOWED_TRANSITIONS.get(ticket.status, set()))
    return render(request, "ticket_detail.html", ticket=ticket, transitions=transitions, msg=msg, error=error)


@router.post("/tickets/{ticket_id}/status")
def ticket_status(ticket_id: int, status: str = Form(...), session: Session = Depends(get_session)):
    try:
        services.update_ticket(session, ticket_id, TicketUpdate(status=status))
    except (services.TransitionError, ValidationError) as exc:
        return RedirectResponse(f"/tickets/{ticket_id}?error=" + quote(str(exc)[:200]), status_code=303)
    except services.NotFoundError:
        return RedirectResponse("/", status_code=303)
    return RedirectResponse(f"/tickets/{ticket_id}?msg=" + quote("Статус змінено"), status_code=303)


@router.post("/tickets/{ticket_id}/assign")
def ticket_assign(ticket_id: int, assignee: str = Form(""), session: Session = Depends(get_session)):
    try:
        services.update_ticket(session, ticket_id, TicketUpdate(assignee=assignee))
    except (services.NotFoundError, ValidationError):
        return RedirectResponse("/", status_code=303)
    return RedirectResponse(f"/tickets/{ticket_id}?msg=" + quote("Виконавця призначено"), status_code=303)


@router.post("/tickets/{ticket_id}/comments")
def ticket_comment(
    ticket_id: int,
    author: str = Form(""),
    body: str = Form(""),
    session: Session = Depends(get_session),
):
    try:
        services.add_comment(session, ticket_id, CommentCreate(author=author, body=body))
    except ValidationError:
        return RedirectResponse(
            f"/tickets/{ticket_id}?error=" + quote("Вкажіть автора (від 2 символів) і текст коментаря"),
            status_code=303,
        )
    except services.NotFoundError:
        return RedirectResponse("/", status_code=303)
    return RedirectResponse(f"/tickets/{ticket_id}?msg=" + quote("Коментар додано"), status_code=303)
