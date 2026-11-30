"""Проверка, что API запущено."""

from fastapi import APIRouter

from price_tracker.api.schemas import HealthResponse


class HealthRouter:
    """Собирает служебный маршрут для healthcheck контейнера."""

    def build(self) -> APIRouter:
        """Создать роутер."""
        router = APIRouter(tags=["health"])
        router.add_api_route("/health", self.get_health, methods=["GET"], summary="Состояние API")
        return router

    @staticmethod
    async def get_health() -> HealthResponse:
        """Ответ не зависит от базы данных."""
        return HealthResponse(status="ok")
