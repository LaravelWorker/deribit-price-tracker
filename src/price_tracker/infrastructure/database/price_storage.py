"""Запись и удаление цен в PostgreSQL."""

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager

from sqlalchemy.exc import DBAPIError

from price_tracker.application.interfaces import PriceStorage
from price_tracker.domain.collected_price import CollectedPrice
from price_tracker.domain.exceptions import PriceStorageError
from price_tracker.infrastructure.database.database import Database
from price_tracker.infrastructure.database.price_repository import SqlAlchemyPriceRepository


class PostgresPriceStorage(PriceStorage):
    """Выполняет каждое действие одной транзакцией и переводит сбои базы в ошибку домена."""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def save(self, prices: Sequence[CollectedPrice]) -> int:
        """Сохранить цены одной транзакцией."""
        async with self._repository() as repository:
            return await repository.add_many(prices)

    async def delete_older_than(self, timestamp: int) -> int:
        """Удалить цены старше указанного времени."""
        async with self._repository() as repository:
            return await repository.delete_older_than(timestamp)

    @asynccontextmanager
    async def _repository(self) -> AsyncIterator[SqlAlchemyPriceRepository]:
        try:
            async with self._database.session() as session:
                yield SqlAlchemyPriceRepository(session)
        except DBAPIError as error:
            # orig — ошибка драйвера без текста запроса: в нём сотни значений.
            raise PriceStorageError(f"ошибка базы: {error.orig!r}") from error
        except OSError as error:
            raise PriceStorageError(f"база недоступна: {error!r}") from error
