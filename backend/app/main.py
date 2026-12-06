"""FastAPI 应用组装：数据库、鉴权外壳、路由与（可选）静态前端。"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import envelope
from .config import Settings, get_settings
from .db import Database
from .routers import auth, connections, conversations, demands, health, match, sourcing, supplies, zhihu
from .seed import seed_if_empty

logger = logging.getLogger("outsea.app")

ROUTERS = (
    health.router,
    auth.router,
    demands.router,
    supplies.router,
    match.router,
    zhihu.router,
    connections.router,
    conversations.router,
    sourcing.router,
)


class DemoStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if path.replace("\", "/") == "demo/selection.html":
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def _lifespan(_app: FastAPI):
        logger.info(
            "Outsea API ready | env=%s | db=%s", settings.environment, settings.database_url
        )
        yield

    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=_lifespan,
    )

    database = Database(settings.database_url)
    database.create_all()
    app.state.db = database
    app.state.settings = settings

    if settings.seed_on_startup:
        seed_if_empty(database.session())

    envelope.install(app)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    for router in ROUTERS:
        app.include_router(router, prefix=settings.api_prefix)

    static_dir = Path(settings.static_dir)
    if (static_dir / "index.html").is_file():
        app.mount("/", DemoStaticFiles(directory=static_dir, html=True), name="spa")

    return app
