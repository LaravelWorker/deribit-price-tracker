"""Системные часы."""

import time

from price_tracker.application.interfaces import Clock


class SystemClock(Clock):
    """Часы машины, на которой работает процесс."""

    def now(self) -> int:
        """Вернуть текущее время, UNIX timestamp в секундах."""
        return int(time.time())
