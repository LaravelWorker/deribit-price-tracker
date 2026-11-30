import pytest
from aiohttp.test_utils import unused_port
from sqlalchemy import make_url

from price_tracker.domain.exceptions import PriceStorageError
from price_tracker.infrastructure.database.database import Database
from price_tracker.infrastructure.database.price_storage import PostgresPriceStorage
from tests.fakes import PriceRecordFactory


async def test_unreachable_database_becomes_storage_error() -> None:
    url = f"postgresql+asyncpg://user:password@127.0.0.1:{unused_port()}/db"
    database = Database(make_url(url))
    price = PriceRecordFactory.collected(PriceRecordFactory.btc(100))

    with pytest.raises(PriceStorageError, match="база недоступна"):
        await PostgresPriceStorage(database).save([price])
    with pytest.raises(PriceStorageError, match="база недоступна"):
        await PostgresPriceStorage(database).delete_older_than(100)

    await database.dispose()
