"""Таблицы базы данных."""

from decimal import Decimal

from sqlalchemy import BigInteger, CheckConstraint, Identity, Numeric, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Базовый класс моделей."""


class PriceModel(Base):
    """Строка таблицы цен.

    Уникальность (ticker, timestamp) защищает от дублей, а её индекс обслуживает
    все запросы: фильтр по тикеру и сортировку по времени.
    """

    __tablename__ = "prices"
    __table_args__ = (
        UniqueConstraint("ticker", "timestamp", name="uq_prices_ticker_timestamp"),
        CheckConstraint("price > 0", name="ck_prices_price_positive"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    ticker: Mapped[str] = mapped_column(String(16))
    price: Mapped[Decimal] = mapped_column(Numeric)
    timestamp: Mapped[int] = mapped_column(BigInteger)
