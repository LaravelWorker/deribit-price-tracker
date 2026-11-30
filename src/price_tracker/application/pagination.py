"""Параметры постраничной выдачи."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Pagination:
    """Срез выборки; limit=None означает «без ограничения»."""

    limit: int | None = None
    offset: int = 0
