from price_tracker.application.price_cleaner import PriceCleaner
from tests.fakes import FakeClock, FakePriceStorage, PriceRecordFactory
from tests.moments import Day


async def test_only_expired_prices_are_deleted() -> None:
    week = 7 * 86_400
    expired = PriceRecordFactory.collected(PriceRecordFactory.btc(Day.START - week - 1))
    boundary = PriceRecordFactory.collected(PriceRecordFactory.btc(Day.START - week))
    fresh = PriceRecordFactory.collected(PriceRecordFactory.eth(Day.START))
    storage = FakePriceStorage()
    storage.prices = [expired, boundary, fresh]

    deleted = await PriceCleaner(storage, FakeClock(Day.START), retention_days=7).delete_expired()

    assert deleted == 1
    assert storage.prices == [boundary, fresh]
