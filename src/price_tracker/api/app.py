"""Сборка FastAPI-приложения."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TypedDict

from fastapi import FastAPI

from price_tracker.api.error_handlers import register_error_handlers
from price_tracker.api.routers.liveness import LivenessRouter
from price_tracker.api.routers.prices import PriceRouter
from price_tracker.config import Settings
from price_tracker.infrastructure.database.database import Database


class ApplicationState(TypedDict):
    """Ресурсы, доступные эндпоинтам через request.state."""

    database: Database


class ApplicationFactory:
    """Создаёт приложение с переданными настройками."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def create(self) -> FastAPI:
        """Собрать приложение."""
        app = FastAPI(title="Deribit Price Tracker", lifespan=self._lifespan)
        app.include_router(PriceRouter().build())
        app.include_router(LivenessRouter().build())
        register_error_handlers(app)
        return app

    @asynccontextmanager
    async def _lifespan(self, app: FastAPI) -> AsyncIterator[ApplicationState]:
        database = Database(self._settings.database_url)
        try:
            yield {"database": database}
        finally:
            await database.dispose()


def create_app() -> FastAPI:
    """Точка входа для uvicorn --factory."""
    return ApplicationFactory(Settings()).create()
