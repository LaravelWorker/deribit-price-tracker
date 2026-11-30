"""Период для фильтрации цен по дате."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import ClassVar

from price_tracker.domain.exceptions import InvalidDateRangeError


@dataclass(frozen=True, slots=True)
class DateRange:
    """Период в днях UTC, обе границы включены.

    Любая из границ может отсутствовать, но не обе сразу.
    """

    SECONDS_PER_DAY: ClassVar[int] = 86_400

    date_from: date | None
    date_to: date | None

    def __post_init__(self) -> None:
        if self.date_from is None and self.date_to is None:
            raise InvalidDateRangeError("Укажите date_from, date_to или обе даты")
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise InvalidDateRangeError("date_from не может быть позже date_to")

    @property
    def start_timestamp(self) -> int | None:
        """Первая секунда периода."""
        return None if self.date_from is None else self._midnight(self.date_from)

    @property
    def end_timestamp(self) -> int | None:
        """Первая секунда после периода (граница не включается)."""
        if self.date_to is None:
            return None
        # Сутки прибавляются к числу, а не к дате: date.max + 1 день не существует.
        return self._midnight(self.date_to) + self.SECONDS_PER_DAY

    @staticmethod
    def _midnight(day: date) -> int:
        return int(datetime.combine(day, time.min, tzinfo=UTC).timestamp())
