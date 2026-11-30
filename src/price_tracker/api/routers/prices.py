"""Эндпоинты для чтения сохранённых цен."""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from price_tracker.api.dependencies import (
    get_date_range,
    get_pagination,
    get_price_query_service,
)
from price_tracker.api.schemas import ErrorResponse, PriceResponse
from price_tracker.application.pagination import Pagination
from price_tracker.application.price_query_service import PriceQueryService
from price_tracker.domain.date_range import DateRange
from price_tracker.domain.ticker import Ticker

type TickerQuery = Annotated[Ticker, Query(description="Тикер валюты")]
type PaginationQuery = Annotated[Pagination, Depends(get_pagination)]
type DateRangeQuery = Annotated[DateRange, Depends(get_date_range)]
type PriceService = Annotated[PriceQueryService, Depends(get_price_query_service)]


class PriceRouter:
    """Собирает маршруты чтения цен."""

    def build(self) -> APIRouter:
        """Создать роутер с тремя GET-методами."""
        router = APIRouter(prefix="/api/v1/prices", tags=["prices"])
        router.add_api_route(
            "",
            self.get_prices,
            methods=["GET"],
            summary="Все сохранённые цены валюты",
        )
        router.add_api_route(
            "/latest",
            self.get_latest_price,
            methods=["GET"],
            summary="Последняя цена валюты",
            responses={HTTPStatus.NOT_FOUND: {"model": ErrorResponse}},
        )
        router.add_api_route(
            "/by-date",
            self.get_prices_by_date,
            methods=["GET"],
            summary="Цены валюты с фильтром по дате",
        )
        return router

    @staticmethod
    async def get_prices(
        ticker: TickerQuery, pagination: PaginationQuery, service: PriceService
    ) -> list[PriceResponse]:
        """Записи отсортированы от старых к новым."""
        records = await service.get_all(ticker, pagination)
        return [PriceResponse.from_record(record) for record in records]

    @staticmethod
    async def get_latest_price(ticker: TickerQuery, service: PriceService) -> PriceResponse:
        """Если для валюты ещё нет цен, вернётся 404."""
        return PriceResponse.from_record(await service.get_latest(ticker))

    @staticmethod
    async def get_prices_by_date(
        ticker: TickerQuery,
        date_range: DateRangeQuery,
        pagination: PaginationQuery,
        service: PriceService,
    ) -> list[PriceResponse]:
        """Даты в UTC, обе границы включены; нужна хотя бы одна из них."""
        records = await service.get_by_date_range(ticker, date_range, pagination)
        return [PriceResponse.from_record(record) for record in records]
