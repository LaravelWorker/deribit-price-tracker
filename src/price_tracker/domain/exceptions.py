"""Ошибки предметной области."""


class PriceTrackerError(Exception):
    """Базовая ошибка приложения."""


class PriceProviderError(PriceTrackerError):
    """Источник цен недоступен или вернул некорректный ответ."""


class PriceNotFoundError(PriceTrackerError):
    """Для тикера ещё нет сохранённых цен."""


class InvalidDateRangeError(PriceTrackerError):
    """Период задан неверно."""
