"""Запись собранных цен в PostgreSQL."""

from collections.abc import Sequence

from sqlalchemy.exc import DBAPIError

from price_tracker.application.interfaces import PriceStorage
from price_tracker.domain.collected_price import CollectedPrice
from price_tracker.domain.exceptions import PriceStorageError
from price_tracker.infrastructure.database.database import Database
from price_tracker.infrastructure.database.price_repository import SqlAlchemyPriceRepository


class PostgresPriceStorage(PriceStorage):
    """Сохраняет порцию цен одной транзакцией и переводит сбои базы в ошибку домена."""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def save(self, prices: Sequence[CollectedPrice]) -> int:
        """Сохранить цены одной транзакцией."""
        try:
            async with self._database.session() as session:
                return await SqlAlchemyPriceRepository(session).add_many(prices)
        except DBAPIError as error:
            # orig — ошибка драйвера без текста запроса: в нём сотни значений.
            raise PriceStorageError(f"ошибка базы: {error.orig!r}") from error
        except OSError as error:
            raise PriceStorageError(f"база недоступна: {error!r}") from error
