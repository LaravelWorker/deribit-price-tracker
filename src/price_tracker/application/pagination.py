"""Параметры постраничной выдачи."""

from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True, slots=True)
class Pagination:
    """Срез выборки: сколько записей вернуть и сколько пропустить."""

    # Сутки при одной записи в минуту: запрос за день обычно помещается на страницу.
    DEFAULT_LIMIT: ClassVar[int] = 1_440
    MAX_LIMIT: ClassVar[int] = 10_000
    DEFAULT_OFFSET: ClassVar[int] = 0
    MAX_OFFSET: ClassVar[int] = 2**31 - 1

    limit: int = DEFAULT_LIMIT
    offset: int = DEFAULT_OFFSET
