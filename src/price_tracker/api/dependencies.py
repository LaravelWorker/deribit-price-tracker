"""Зависимости эндпоинтов."""

from collections.abc import AsyncIterator
from datetime import date
from typing import Annotated

from fastapi import Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from price_tracker.application.pagination import Pagination
from price_tracker.application.price_query_service import PriceQueryService
from price_tracker.domain.date_range import DateRange
from price_tracker.infrastructure.database.database import Database
from price_tracker.infrastructure.database.price_repository import SqlAlchemyPriceRepository


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Сессия базы данных на время запроса."""
    database: Database = request.state.database
    async with database.session() as session:
        yield session


def get_price_query_service(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> PriceQueryService:
    """Сервис чтения цен."""
    return PriceQueryService(SqlAlchemyPriceRepository(session))


def get_pagination(
    limit: Annotated[
        int, Query(ge=1, le=Pagination.MAX_LIMIT, description="Сколько записей вернуть")
    ] = Pagination.DEFAULT_LIMIT,
    offset: Annotated[
        int, Query(ge=0, le=Pagination.MAX_OFFSET, description="Сколько записей пропустить")
    ] = Pagination.DEFAULT_OFFSET,
) -> Pagination:
    """Параметры постраничной выдачи."""
    return Pagination(limit=limit, offset=offset)


def get_date_range(
    date_from: Annotated[date | None, Query(description="Первый день периода, UTC")] = None,
    date_to: Annotated[date | None, Query(description="Последний день периода, UTC")] = None,
) -> DateRange:
    """Период фильтрации по дате."""
    return DateRange(date_from=date_from, date_to=date_to)
