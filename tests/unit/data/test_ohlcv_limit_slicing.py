from unittest.mock import AsyncMock, MagicMock

import pandas.testing as pdt

from data.data_provider import MarketDataProvider
from strategy.multi_timeframe import MultiTimeframeAnalyzer


class _DictRedis:
    def __init__(self):
        self.store = {}

    async def get(self, key):
        return self.store.get(key)

    async def set(self, key, value, ex=None):
        self.store[key] = value


def _provider(redis_client, frame):
    provider = MarketDataProvider(MagicMock(), MagicMock())
    provider.session = MagicMock()
    provider.session.closed = False
    provider.redis = redis_client
    provider.ohlcv_store = None
    provider.config_manager.get_cache_ttl.return_value = 300
    provider.config_manager.get.return_value = 2
    provider.binance_fetcher = AsyncMock()

    async def fake_fetch(symbol, timeframe, limit=1000):
        return frame.tail(limit).copy()

    provider.binance_fetcher.get_historical_ohlc = AsyncMock(side_effect=fake_fetch)
    provider.coindesk_fetcher = None
    return provider


async def test_warm_cache_slices_to_requested_limit(valid_1h_ohlcv):
    redis = _DictRedis()
    provider = _provider(redis, valid_1h_ohlcv)

    first = await provider.fetch_ohlcv_data("BTC/USDT", "1h", limit=600)
    assert len(first) == 600
    assert provider.binance_fetcher.get_historical_ohlc.await_count == 1

    sliced = await provider.fetch_ohlcv_data("BTC/USDT", "1h", limit=200)

    assert provider.binance_fetcher.get_historical_ohlc.await_count == 1
    assert len(sliced) == 200
    assert list(sliced.index) == list(first.index[-200:].as_unit("ms"))
    again = await provider.fetch_ohlcv_data("BTC/USDT", "1h", limit=200)
    pdt.assert_frame_equal(sliced, again)


async def test_higher_tf_data_slices_warm_cache(valid_1h_ohlcv):
    redis = _DictRedis()
    provider = _provider(redis, valid_1h_ohlcv)
    await provider.fetch_ohlcv_data("BTC/USDT", "1h", limit=600)
    analyzer = MultiTimeframeAnalyzer(provider, MagicMock())

    frame = await analyzer._get_higher_tf_data("BTC/USDT", "1h")

    assert frame is not None
    assert len(frame) == 200
    assert provider.binance_fetcher.get_historical_ohlc.await_count == 1
