"""Точка входу ASGI-застосунку HelpDesk."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, generate_latest

from . import api, metrics, web
from .config import Settings
from .db import check_db, init_db, make_engine, make_session_factory


def create_app(settings: Settings | None = None, create_schema: bool = False) -> FastAPI:
    settings = settings or Settings.from_env()
    engine = make_engine(settings.database_url)
    if create_schema:
        init_db(engine)

    app = FastAPI(
        title="HelpDesk API",
        version=settings.version,
        description="Інформаційна система обліку заявок технічної підтримки",
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)

    metrics.STATS_COLLECTOR.session_factory = app.state.session_factory
    metrics.APP_INFO.info(
        {
            "version": settings.version,
            "git_sha": settings.git_sha,
            "instance": settings.instance,
            "environment": settings.environment,
        }
    )

    app.add_middleware(metrics.PrometheusMiddleware, instance=settings.instance)
    app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "static")), name="static")
    app.include_router(api.router)
    app.include_router(web.router)

    @app.get("/health/live", tags=["system"])
    def liveness():
        return {"status": "ok"}

    @app.get("/health", tags=["system"])
    def health():
        db_ok = check_db(app.state.engine)
        body = {
            "status": "ok" if db_ok else "degraded",
            "database": "ok" if db_ok else "unavailable",
            "version": settings.version,
            "git_sha": settings.git_sha,
            "instance": settings.instance,
        }
        return JSONResponse(body, status_code=200 if db_ok else 503)

    @app.get("/version", tags=["system"])
    def version():
        return {"version": settings.version, "git_sha": settings.git_sha, "instance": settings.instance}

    @app.get("/metrics", include_in_schema=False)
    def prometheus_metrics():
        return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()
