"""Сценарий: забрать текущую цену и сохранить её."""

from price_tracker.application.interfaces import PriceProvider, PriceRepository
from price_tracker.domain.price_record import PriceRecord
from price_tracker.domain.ticker import Ticker


class PriceCollector:
    """Переносит текущую цену из источника в хранилище."""

    def __init__(self, provider: PriceProvider, repository: PriceRepository) -> None:
        self._provider = provider
        self._repository = repository

    async def collect(self, ticker: Ticker) -> PriceRecord:
        """Сохранить и вернуть текущую цену тикера."""
        record = await self._provider.get_current_price(ticker)
        await self._repository.add(record)
        return record
