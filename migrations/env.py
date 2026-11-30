"""Окружение Alembic: адрес базы берётся из настроек приложения."""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import URL, Connection, pool
from sqlalchemy.ext.asyncio import create_async_engine

from price_tracker.config import Settings
from price_tracker.infrastructure.database.models import Base


class MigrationRunner:
    """Применяет миграции к базе или печатает их SQL."""

    def __init__(self, database_url: URL) -> None:
        self._database_url = database_url

    def run(self) -> None:
        """Выбрать режим, заданный командой alembic."""
        if context.is_offline_mode():
            self._run_offline()
        else:
            asyncio.run(self._run_online())

    def _run_offline(self) -> None:
        context.configure(url=self._database_url, target_metadata=Base.metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()

    async def _run_online(self) -> None:
        engine = create_async_engine(self._database_url, poolclass=pool.NullPool)
        try:
            async with engine.connect() as connection:
                await connection.run_sync(self._migrate)
        finally:
            await engine.dispose()

    @staticmethod
    def _migrate(connection: Connection) -> None:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)

MigrationRunner(Settings().database_url).run()
