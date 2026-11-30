"""Моменты времени, общие для тестов."""

from datetime import date
from typing import ClassVar


class Day:
    """Сутки 2026-11-30 в UTC."""

    DATE: ClassVar[date] = date(2026, 11, 30)
    START: ClassVar[int] = 1_795_996_800
