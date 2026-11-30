"""Проверка, что процесс API жив."""

from fastapi import APIRouter

from price_tracker.api.schemas import LivenessResponse


class LivenessRouter:
    """Собирает служебный маршрут, по которому Docker узнаёт, что процесс API отвечает.

    Клиентам он не нужен, поэтому в документацию не входит.
    """

    def build(self) -> APIRouter:
        """Создать роутер."""
        router = APIRouter(include_in_schema=False)
        router.add_api_route("/liveness", self.get_liveness, methods=["GET"])
        return router

    @staticmethod
    async def get_liveness() -> LivenessResponse:
        """Базу и Redis не проверяет: если они недоступны, перезапуск API не поможет."""
        return LivenessResponse(status="alive")
