"""Общие фикстуры интеграционных тестов: настоящий PostgreSQL из TEST_DATABASE_URL."""

import os
from collections.abc import AsyncIterator

import pytest
from pydantic import SecretStr
from sqlalchemy import delete, make_url

from price_tracker.config import Settings
from price_tracker.infrastructure.database.database import Database
from price_tracker.infrastructure.database.models import PriceModel


@pytest.fixture
def settings() -> Settings:
    """Настройки приложения, указывающие на тестовую базу."""
    url = make_url(os.environ["TEST_DATABASE_URL"])
    return Settings(
        postgres_host=url.host or "localhost",
        postgres_port=url.port or 5432,
        postgres_user=url.username or "",
        postgres_password=SecretStr(url.password or ""),
        postgres_db=url.database or "",
    )


@pytest.fixture
async def database(settings: Settings) -> AsyncIterator[Database]:
    """База с пустой таблицей цен; после теста таблица очищается снова."""
    database = Database(settings.database_url)
    try:
        async with database.session() as session:
            await session.execute(delete(PriceModel))
        yield database
        async with database.session() as session:
            await session.execute(delete(PriceModel))
    finally:
        await database.dispose()
