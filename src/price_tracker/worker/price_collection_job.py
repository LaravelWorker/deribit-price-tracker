"""Один запуск сбора цены со всеми его ресурсами."""

import aiohttp

from price_tracker.application.price_collector import PriceCollector
from price_tracker.config import Settings
from price_tracker.domain.price_record import PriceRecord
from price_tracker.domain.ticker import Ticker
from price_tracker.infrastructure.database.database import Database
from price_tracker.infrastructure.database.price_repository import SqlAlchemyPriceRepository
from price_tracker.infrastructure.deribit.client import DeribitClient


class PriceCollectionJob:
    """Собирает зависимости сценария и освобождает их после выполнения.

    Каждая задача Celery работает в новом цикле событий, а соединения привязаны
    к своему циклу, поэтому ресурсы создаются заново на каждый запуск.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def execute(self, ticker: Ticker) -> PriceRecord:
        """Забрать цену с биржи и сохранить её."""
        database = Database(self._settings.database_url)
        timeout = aiohttp.ClientTimeout(total=self._settings.deribit_timeout_seconds)
        try:
            async with (
                aiohttp.ClientSession(timeout=timeout) as http_session,
                database.session() as database_session,
            ):
                collector = PriceCollector(
                    provider=DeribitClient(http_session, self._settings.deribit_api_url),
                    repository=SqlAlchemyPriceRepository(database_session),
                )
                return await collector.collect(ticker)
        finally:
            await database.dispose()
