"""API целиком: запуск приложения с lifespan и чтение из настоящего PostgreSQL."""

import os

import pytest
from fastapi.testclient import TestClient

from price_tracker.api.app import ApplicationFactory
from price_tracker.config import Settings
from price_tracker.domain.collection_minute import CollectionMinute
from price_tracker.infrastructure.database.database import Database
from price_tracker.infrastructure.database.price_repository import SqlAlchemyPriceRepository
from tests.fakes import PriceRecordFactory

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif("TEST_DATABASE_URL" not in os.environ, reason="нет тестовой базы"),
]


@pytest.fixture
async def saved_timestamps(database: Database) -> list[int]:
    """Сохранить три цены btc_usd и вернуть их время по возрастанию."""
    timestamps = [1_795_996_800, 1_795_996_860, 1_795_996_920]
    async with database.session() as session:
        repository = SqlAlchemyPriceRepository(session)
        for timestamp in reversed(timestamps):
            record = PriceRecordFactory.btc(timestamp, "59295.63")
            await repository.add(record, CollectionMinute.containing(timestamp))
    return timestamps


# Тесты синхронные: TestClient сам запускает приложение вместе с его lifespan.
def test_api_reads_saved_prices(settings: Settings, saved_timestamps: list[int]) -> None:
    with TestClient(ApplicationFactory(settings).create()) as client:
        everything = client.get("/api/v1/prices", params={"ticker": "btc_usd"})
        latest = client.get("/api/v1/prices/latest", params={"ticker": "btc_usd"})
        by_date = client.get(
            "/api/v1/prices/by-date",
            params={"ticker": "btc_usd", "date_from": "2026-11-30", "limit": 1, "offset": 1},
        )

    assert [item["timestamp"] for item in everything.json()] == saved_timestamps
    assert latest.json() == {
        "ticker": "btc_usd",
        "price": "59295.63",
        "timestamp": saved_timestamps[-1],
    }
    assert [item["timestamp"] for item in by_date.json()] == [saved_timestamps[1]]


def test_api_on_empty_database(settings: Settings, database: Database) -> None:
    with TestClient(ApplicationFactory(settings).create()) as client:
        everything = client.get("/api/v1/prices", params={"ticker": "eth_usd"})
        latest = client.get("/api/v1/prices/latest", params={"ticker": "eth_usd"})

    assert (everything.status_code, everything.json()) == (200, [])
    assert latest.status_code == 404
