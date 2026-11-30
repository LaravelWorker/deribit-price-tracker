"""Сценарий: удалить цены, срок хранения которых истёк."""

from typing import ClassVar

from price_tracker.application.interfaces import Clock, PriceStorage


class PriceCleaner:
    """Удаляет цены старше заданного числа дней. Возраст считается по времени цены."""

    SECONDS_PER_DAY: ClassVar[int] = 86_400

    def __init__(self, storage: PriceStorage, clock: Clock, retention_days: int) -> None:
        self._storage = storage
        self._clock = clock
        self._retention_days = retention_days

    async def delete_expired(self) -> int:
        """Удалить устаревшие цены и вернуть их число."""
        oldest_kept = self._clock.now() - self._retention_days * self.SECONDS_PER_DAY
        return await self._storage.delete_older_than(oldest_kept)
