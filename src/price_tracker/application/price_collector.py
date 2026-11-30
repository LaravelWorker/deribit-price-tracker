"""Сценарий: забрать текущую цену и сохранить её."""

from dataclasses import dataclass

from price_tracker.application.interfaces import Clock, PriceProvider, PriceRepository
from price_tracker.domain.collection_minute import CollectionMinute
from price_tracker.domain.price_record import PriceRecord
from price_tracker.domain.ticker import Ticker


@dataclass(frozen=True, slots=True)
class CollectionResult:
    """Полученная цена и признак того, что она сохранена."""

    record: PriceRecord
    is_saved: bool


class PriceCollector:
    """Переносит текущую цену из источника в хранилище, не чаще раза в минуту на тикер."""

    def __init__(self, provider: PriceProvider, repository: PriceRepository, clock: Clock) -> None:
        self._provider = provider
        self._repository = repository
        self._clock = clock

    async def collect(self, ticker: Ticker) -> CollectionResult:
        """Получить цену и сохранить её, если за текущую минуту цены ещё нет."""
        # Минута берётся до запроса: медленный ответ биржи не перенесёт сбор в следующую.
        minute = CollectionMinute.containing(self._clock.now())
        record = await self._provider.get_current_price(ticker)
        is_saved = await self._repository.add(record, minute)
        return CollectionResult(record=record, is_saved=is_saved)
