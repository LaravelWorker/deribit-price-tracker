"""Собранная цена, ещё не записанная в хранилище."""

from dataclasses import dataclass

from price_tracker.domain.collection_minute import CollectionMinute
from price_tracker.domain.price_record import PriceRecord


@dataclass(frozen=True, slots=True)
class CollectedPrice:
    """Цена и минута, за которую она собрана."""

    record: PriceRecord
    minute: CollectionMinute
