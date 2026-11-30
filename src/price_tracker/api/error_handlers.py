"""Перевод ошибок предметной области в HTTP-ответы."""

from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from price_tracker.api.schemas import ErrorResponse
from price_tracker.domain.exceptions import (
    InvalidDateRangeError,
    PriceNotFoundError,
    PriceTrackerError,
)


class DomainErrorHandler:
    """Отвечает заданным кодом на доменную ошибку."""

    def __init__(self, status: HTTPStatus) -> None:
        self._status = status

    async def __call__(self, request: Request, error: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=self._status,
            content=ErrorResponse(detail=str(error)).model_dump(),
        )


def register_error_handlers(app: FastAPI) -> None:
    """Подключить обработчики доменных ошибок."""
    statuses: dict[type[PriceTrackerError], HTTPStatus] = {
        PriceNotFoundError: HTTPStatus.NOT_FOUND,
        InvalidDateRangeError: HTTPStatus.UNPROCESSABLE_ENTITY,
    }
    for error_type, status in statuses.items():
        app.add_exception_handler(error_type, DomainErrorHandler(status))
