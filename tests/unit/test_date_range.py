from datetime import date

import pytest

from price_tracker.domain.date_range import DateRange
from price_tracker.domain.exceptions import InvalidDateRangeError


def test_single_day_covers_whole_day_in_utc() -> None:
    date_range = DateRange(date_from=date(2026, 11, 30), date_to=date(2026, 11, 30))

    assert date_range.start_timestamp == 1_795_996_800
    assert date_range.end_timestamp == 1_795_996_800 + 86_400


def test_missing_bound_is_not_limited() -> None:
    assert DateRange(date_from=date(2026, 11, 30), date_to=None).end_timestamp is None
    assert DateRange(date_from=None, date_to=date(2026, 11, 30)).start_timestamp is None


def test_extreme_dates_do_not_overflow() -> None:
    date_range = DateRange(date_from=date.min, date_to=date.max)

    assert date_range.start_timestamp is not None
    assert date_range.end_timestamp is not None
    assert date_range.start_timestamp < date_range.end_timestamp


def test_empty_range_is_rejected() -> None:
    with pytest.raises(InvalidDateRangeError):
        DateRange(date_from=None, date_to=None)


def test_reversed_range_is_rejected() -> None:
    with pytest.raises(InvalidDateRangeError):
        DateRange(date_from=date(2026, 12, 1), date_to=date(2026, 11, 30))
