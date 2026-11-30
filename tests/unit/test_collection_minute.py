import pytest

from price_tracker.domain.collection_minute import CollectionMinute
from tests.moments import Day


@pytest.mark.parametrize("second", [0, 1, 59])
def test_every_second_belongs_to_its_minute(second: int) -> None:
    assert CollectionMinute.containing(Day.START + second) == CollectionMinute(Day.START)


def test_next_minute_is_different() -> None:
    assert CollectionMinute.containing(Day.START + 60) == CollectionMinute(Day.START + 60)
