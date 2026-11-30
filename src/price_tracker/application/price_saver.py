"""Сценарий: перенести собранные цены из буфера в хранилище."""

from dataclasses import dataclass
from itertools import batched
from typing import ClassVar

from price_tracker.application.interfaces import PriceBuffer, PriceStorage
from price_tracker.domain.collected_price import CollectedPrice


@dataclass(frozen=True, slots=True)
class SavingResult:
    """Итог переноса: сколько цен записано и сколько пропущено как лишние."""

    saved: int
    skipped: int


class PriceSaver:
    """Переносит цены порциями.

    Цена убирается из буфера только после записи в хранилище. Если процесс прервётся
    между этими шагами, она будет записана ещё раз и пропущена как лишняя.
    """

    BATCH_SIZE: ClassVar[int] = 500

    def __init__(self, buffer: PriceBuffer, storage: PriceStorage) -> None:
        self._buffer = buffer
        self._storage = storage

    async def save_buffered(self) -> SavingResult:
        """Перенести все цены из буфера."""
        prices = sorted(await self._buffer.get_all(), key=self._chronological_order)
        saved = 0
        for batch in batched(prices, self.BATCH_SIZE, strict=False):
            saved += await self._storage.save(batch)
            await self._buffer.remove(batch)
        return SavingResult(saved=saved, skipped=len(prices) - saved)

    @staticmethod
    def _chronological_order(price: CollectedPrice) -> tuple[int, str]:
        # Одинаковый порядок вставки не даёт двум одновременным переносам взаимно
        # заблокировать друг друга в базе.
        return price.minute.start_timestamp, price.record.ticker
