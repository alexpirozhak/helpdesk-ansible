"""Метрики Prometheus: технічні (HTTP) та бізнесові (заявки).

Застосунок віддає метрики на ендпоінті /metrics у текстовому форматі
Prometheus (pull-модель): сервер Prometheus сам періодично їх опитує.
"""

from __future__ import annotations

import time
from collections.abc import Iterable

from prometheus_client import REGISTRY, Counter, Gauge, Histogram, Info
from prometheus_client.core import GaugeMetricFamily
from sqlalchemy import func, select
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

HTTP_REQUESTS = Counter(
    "helpdesk_http_requests_total",
    "Кількість HTTP-запитів",
    ["method", "handler", "status"],
)
HTTP_LATENCY = Histogram(
    "helpdesk_http_request_duration_seconds",
    "Час обробки HTTP-запиту, секунди",
    ["method", "handler"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)
HTTP_IN_PROGRESS = Gauge(
    "helpdesk_http_requests_in_progress",
    "Кількість запитів, що обробляються в цей момент",
)
TICKETS_CREATED = Counter(
    "helpdesk_tickets_created_total",
    "Кількість створених заявок",
    ["priority", "category"],
)
STATUS_CHANGES = Counter(
    "helpdesk_ticket_status_changes_total",
    "Кількість змін статусу заявок",
    ["from_status", "to_status"],
)
COMMENTS_ADDED = Counter("helpdesk_comments_added_total", "Кількість доданих коментарів")
APP_INFO = Info("helpdesk_app", "Версія та екземпляр застосунку")


class TicketStatsCollector:
    """Колектор, що під час кожного scrape читає агреговані дані з БД."""

    def __init__(self) -> None:
        self.session_factory = None

    def describe(self) -> Iterable:
        return []

    def collect(self) -> Iterable:
        from .models import OPEN_STATUSES, Ticket

        by_status = GaugeMetricFamily(
            "helpdesk_tickets", "Поточна кількість заявок за статусом", labels=["status"]
        )
        overdue = GaugeMetricFamily("helpdesk_tickets_overdue", "Кількість відкритих заявок із порушеним SLA")
        db_up = GaugeMetricFamily("helpdesk_db_up", "Доступність бази даних (1 — доступна)")
        scrape_time = GaugeMetricFamily(
            "helpdesk_db_stats_scrape_seconds", "Час отримання статистики з БД, секунди"
        )
        if self.session_factory is None:
            return
        started = time.perf_counter()
        try:
            with self.session_factory() as session:
                rows = session.execute(select(Ticket.status, func.count()).group_by(Ticket.status)).all()
                open_tickets = session.scalars(select(Ticket).where(Ticket.status.in_(OPEN_STATUSES))).all()
            counts = {status: 0 for status in ("new", "in_progress", "resolved", "closed")}
            counts.update({status: count for status, count in rows})
            for status, count in counts.items():
                by_status.add_metric([status], count)
            overdue.add_metric([], sum(1 for t in open_tickets if t.is_overdue))
            db_up.add_metric([], 1)
            yield by_status
            yield overdue
        except Exception:
            db_up.add_metric([], 0)
        scrape_time.add_metric([], time.perf_counter() - started)
        yield db_up
        yield scrape_time


STATS_COLLECTOR = TicketStatsCollector()
REGISTRY.register(STATS_COLLECTOR)


class PrometheusMiddleware:
    """ASGI-middleware: рахує запити, вимірює затримку, додає заголовок X-Served-By."""

    def __init__(self, app: ASGIApp, instance: str) -> None:
        self.app = app
        self.instance = instance

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        status_code = 500
        started = time.perf_counter()

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = MutableHeaders(scope=message)
                headers.append("X-Served-By", self.instance)
            await send(message)

        HTTP_IN_PROGRESS.inc()
        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            HTTP_IN_PROGRESS.dec()
            handler = self._handler_name(scope)
            method = scope.get("method", "GET")
            HTTP_REQUESTS.labels(method, handler, str(status_code)).inc()
            HTTP_LATENCY.labels(method, handler).observe(time.perf_counter() - started)

    @staticmethod
    def _handler_name(scope: Scope) -> str:
        route = scope.get("route")
        path = getattr(route, "path", None)
        if path:
            return path
        if scope.get("path", "").startswith("/static"):
            return "/static"
        return "unmatched"  # обмежуємо кардинальність міток для 404
