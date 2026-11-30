"""Одно удаление устаревших цен со всеми его ресурсами."""

from price_tracker.application.interfaces import Clock
from price_tracker.application.price_cleaner import PriceCleaner
from price_tracker.config import Settings
from price_tracker.infrastructure.database.database import Database
from price_tracker.infrastructure.database.price_storage import PostgresPriceStorage


class PriceCleaningJob:
    """Собирает зависимости сценария и освобождает их после выполнения."""

    def __init__(self, settings: Settings, clock: Clock, retention_days: int) -> None:
        self._settings = settings
        self._clock = clock
        self._retention_days = retention_days

    async def execute(self) -> int:
        """Удалить устаревшие цены и вернуть их число."""
        database = Database(self._settings.database_url)
        try:
            storage = PostgresPriceStorage(database)
            return await PriceCleaner(storage, self._clock, self._retention_days).delete_expired()
        finally:
            await database.dispose()
