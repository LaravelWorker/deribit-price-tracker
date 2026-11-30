"""Один перенос цен из буфера в базу со всеми его ресурсами."""

from price_tracker.application.price_saver import PriceSaver, SavingResult
from price_tracker.config import Settings
from price_tracker.infrastructure.buffer.price_buffer import RedisPriceBuffer
from price_tracker.infrastructure.database.database import Database
from price_tracker.infrastructure.database.price_storage import PostgresPriceStorage


class PriceSavingJob:
    """Собирает зависимости сценария и освобождает их после выполнения."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def execute(self) -> SavingResult:
        """Перенести накопленные цены. С пустым буфером соединение с базой не открывается."""
        database = Database(self._settings.database_url)
        try:
            async with RedisPriceBuffer.open(self._settings.price_buffer_url) as buffer:
                return await PriceSaver(buffer, PostgresPriceStorage(database)).save_buffered()
        finally:
            await database.dispose()
