"""Подключение к базе данных."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import URL
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


class Database:
    """Владеет пулом соединений и выдаёт сессии.

    Соединения asyncpg привязаны к циклу событий, поэтому экземпляр живёт
    не дольше цикла, в котором используется.
    """

    def __init__(self, url: URL) -> None:
        self._engine = create_async_engine(url, pool_pre_ping=True)
        self._session_factory = async_sessionmaker(self._engine, expire_on_commit=False)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """Сессия с транзакцией: commit при успехе, rollback при ошибке."""
        async with self._session_factory.begin() as session:
            yield session

    async def dispose(self) -> None:
        """Закрыть все соединения."""
        await self._engine.dispose()
