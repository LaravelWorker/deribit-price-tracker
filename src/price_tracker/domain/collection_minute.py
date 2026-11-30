"""Минута, за которую собрана цена."""

from dataclasses import dataclass
from typing import ClassVar, Self


@dataclass(frozen=True, slots=True)
class CollectionMinute:
    """Минута по часам сборщика: по ним работает расписание.

    Время биржи для этого не подходит. Если часы сборщика спешат хотя бы на секунду,
    плановый сбор попадает на предыдущую минуту биржи.
    """

    SECONDS_PER_MINUTE: ClassVar[int] = 60

    start_timestamp: int

    @classmethod
    def containing(cls, timestamp: int) -> Self:
        """Минута, в которую попадает указанный момент."""
        return cls(timestamp - timestamp % cls.SECONDS_PER_MINUTE)
