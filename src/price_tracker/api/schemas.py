"""Форматы ответов API."""

from decimal import Decimal
from typing import Self

from pydantic import BaseModel, Field

from price_tracker.domain.price_record import PriceRecord
from price_tracker.domain.ticker import Ticker


class PriceResponse(BaseModel):
    """Сохранённая цена; price отдаётся строкой, чтобы не терять точность."""

    ticker: Ticker
    price: Decimal = Field(examples=["59295.63"])
    timestamp: int = Field(description="UNIX timestamp в секундах", examples=[1796029949])

    @classmethod
    def from_record(cls, record: PriceRecord) -> Self:
        """Собрать ответ из доменного объекта."""
        return cls(ticker=record.ticker, price=record.price, timestamp=record.timestamp)


class ErrorResponse(BaseModel):
    """Описание ошибки."""

    detail: str


class LivenessResponse(BaseModel):
    """Признак того, что процесс API жив."""

    status: str
