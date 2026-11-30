"""Сценарии чтения сохранённых цен."""

from collections.abc import Sequence

from price_tracker.application.interfaces import PriceRepository
from price_tracker.application.pagination import Pagination
from price_tracker.domain.date_range import DateRange
from price_tracker.domain.exceptions import PriceNotFoundError
from price_tracker.domain.price_record import PriceRecord
from price_tracker.domain.ticker import Ticker


class PriceQueryService:
    """Отвечает на запросы о сохранённых ценах."""

    def __init__(self, repository: PriceRepository) -> None:
        self._repository = repository

    async def get_all(self, ticker: Ticker, pagination: Pagination) -> Sequence[PriceRecord]:
        """Все сохранённые цены тикера."""
        return await self._repository.get_all(ticker, pagination)

    async def get_latest(self, ticker: Ticker) -> PriceRecord:
        """Последняя цена тикера или PriceNotFoundError."""
        record = await self._repository.get_latest(ticker)
        if record is None:
            raise PriceNotFoundError(f"Для тикера {ticker} ещё нет сохранённых цен")
        return record

    async def get_by_date_range(
        self, ticker: Ticker, date_range: DateRange, pagination: Pagination
    ) -> Sequence[PriceRecord]:
        """Цены тикера за период."""
        return await self._repository.get_by_date_range(ticker, date_range, pagination)
