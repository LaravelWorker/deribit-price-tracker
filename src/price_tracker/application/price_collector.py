"""Сценарий: забрать текущую цену и положить её в буфер."""

from dataclasses import dataclass

from price_tracker.application.interfaces import Clock, PriceBuffer, PriceProvider
from price_tracker.domain.collected_price import CollectedPrice
from price_tracker.domain.collection_minute import CollectionMinute
from price_tracker.domain.price_record import PriceRecord
from price_tracker.domain.ticker import Ticker


@dataclass(frozen=True, slots=True)
class CollectionResult:
    """Полученная цена и признак того, что она попала в буфер."""

    record: PriceRecord
    is_buffered: bool


class PriceCollector:
    """Собирает цены. От базы данных не зависит: её простой не мешает сбору."""

    def __init__(self, provider: PriceProvider, buffer: PriceBuffer, clock: Clock) -> None:
        self._provider = provider
        self._buffer = buffer
        self._clock = clock

    async def collect(self, ticker: Ticker) -> CollectionResult:
        """Получить цену тикера и положить её в буфер."""
        # Минута берётся до запроса: медленный ответ биржи не перенесёт сбор в следующую.
        minute = CollectionMinute.containing(self._clock.now())
        record = await self._provider.get_current_price(ticker)
        is_buffered = await self._buffer.add(CollectedPrice(record=record, minute=minute))
        return CollectionResult(record=record, is_buffered=is_buffered)
