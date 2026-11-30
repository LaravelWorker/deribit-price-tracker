import pytest

from price_tracker.domain.collection_minute import CollectionMinute

MINUTE_START = 1_795_996_800  # 2026-11-30 00:00:00 UTC


@pytest.mark.parametrize("second", [0, 1, 59])
def test_every_second_belongs_to_its_minute(second: int) -> None:
    assert CollectionMinute.containing(MINUTE_START + second) == CollectionMinute(MINUTE_START)


def test_next_minute_is_different() -> None:
    assert CollectionMinute.containing(MINUTE_START + 60) == CollectionMinute(MINUTE_START + 60)
