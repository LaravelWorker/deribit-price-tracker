"""Формат цены в буфере."""

from decimal import Decimal
from typing import Self

from pydantic import BaseModel

from price_tracker.domain.collected_price import CollectedPrice
from price_tracker.domain.collection_minute import CollectionMinute
from price_tracker.domain.price_record import PriceRecord
from price_tracker.domain.ticker import Ticker


class BufferedPrice(BaseModel):
    """Собранная цена в виде JSON; price хранится строкой и не теряет точность."""

    ticker: Ticker
    price: Decimal
    timestamp: int
    collection_minute: int

    @classmethod
    def from_domain(cls, price: CollectedPrice) -> Self:
        """Собрать из доменного объекта."""
        return cls(
            ticker=price.record.ticker,
            price=price.record.price,
            timestamp=price.record.timestamp,
            collection_minute=price.minute.start_timestamp,
        )

    def to_domain(self) -> CollectedPrice:
        """Вернуть доменный объект."""
        return CollectedPrice(
            record=PriceRecord(ticker=self.ticker, price=self.price, timestamp=self.timestamp),
            minute=CollectionMinute(self.collection_minute),
        )
