"""Репозиторий цен на SQLAlchemy."""

from collections.abc import Sequence

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from price_tracker.application.interfaces import PriceRepository
from price_tracker.application.pagination import Pagination
from price_tracker.domain.collection_minute import CollectionMinute
from price_tracker.domain.date_range import DateRange
from price_tracker.domain.price_record import PriceRecord
from price_tracker.domain.ticker import Ticker
from price_tracker.infrastructure.database.models import PriceModel


class SqlAlchemyPriceRepository(PriceRepository):
    """Работает в рамках переданной сессии; транзакцией управляет вызывающий код."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, record: PriceRecord, minute: CollectionMinute) -> bool:
        """Сохранить цену, если за эту минуту у тикера её ещё нет."""
        # Проверка и вставка — одна команда: отдельный SELECT пропустил бы две
        # одновременные задачи. Без указания колонок учитываются оба ограничения.
        statement = (
            insert(PriceModel)
            .values(
                ticker=record.ticker.value,
                price=record.price,
                timestamp=record.timestamp,
                collection_minute=minute.start_timestamp,
            )
            .on_conflict_do_nothing()
            .returning(PriceModel.id)
        )
        return await self._session.scalar(statement) is not None

    async def get_all(self, ticker: Ticker, pagination: Pagination) -> Sequence[PriceRecord]:
        """Вернуть сохранённые цены тикера."""
        return await self._fetch(self._select_by_ticker(ticker), pagination)

    async def get_latest(self, ticker: Ticker) -> PriceRecord | None:
        """Вернуть самую позднюю цену тикера."""
        statement = (
            select(PriceModel)
            .where(PriceModel.ticker == ticker.value)
            .order_by(PriceModel.timestamp.desc())
            .limit(1)
        )
        model = await self._session.scalar(statement)
        return None if model is None else self._to_record(model)

    async def get_by_date_range(
        self, ticker: Ticker, date_range: DateRange, pagination: Pagination
    ) -> Sequence[PriceRecord]:
        """Вернуть цены тикера за период."""
        statement = self._select_by_ticker(ticker)
        if date_range.start_timestamp is not None:
            statement = statement.where(PriceModel.timestamp >= date_range.start_timestamp)
        if date_range.end_timestamp is not None:
            statement = statement.where(PriceModel.timestamp < date_range.end_timestamp)
        return await self._fetch(statement, pagination)

    async def _fetch(
        self, statement: Select[PriceModel], pagination: Pagination
    ) -> Sequence[PriceRecord]:
        paginated = statement.limit(pagination.limit).offset(pagination.offset)
        models = await self._session.scalars(paginated)
        return [self._to_record(model) for model in models]

    @staticmethod
    def _select_by_ticker(ticker: Ticker) -> Select[PriceModel]:
        return (
            select(PriceModel)
            .where(PriceModel.ticker == ticker.value)
            .order_by(PriceModel.timestamp.asc())
        )

    @staticmethod
    def _to_record(model: PriceModel) -> PriceRecord:
        return PriceRecord(
            ticker=Ticker(model.ticker),
            price=model.price,
            timestamp=model.timestamp,
        )
