"""
OHLCV veri çekme ve cache sistemi.
Exchange'den veri alır, DataFrame formatında döndürür.
"""

import time
import logging
import pandas as pd
from typing import Optional

logger = logging.getLogger(__name__)


class MarketData:
    """Piyasa verisi yöneticisi — cache destekli."""

    def __init__(self, exchange):
        self.exchange = exchange
        self._cache = {}
        self._cache_ttl = 30  # saniye

    def get_ohlcv(self, symbol: str, timeframe: str = "1h",
                  limit: int = 100, use_cache: bool = True) -> pd.DataFrame:
        """
        OHLCV verisi çek.
        Cache süresi dolmamışsa cache'den döner.
        """
        cache_key = f"{symbol}_{timeframe}_{limit}"

        if use_cache and cache_key in self._cache:
            cached = self._cache[cache_key]
            if time.time() - cached["time"] < self._cache_ttl:
                return cached["data"]

        try:
            df = self.exchange.fetch_ohlcv(symbol, timeframe, limit)
            self._cache[cache_key] = {"data": df, "time": time.time()}
            return df
        except Exception as e:
            logger.error("OHLCV çekme hatası %s %s: %s", symbol, timeframe, e)
            if cache_key in self._cache:
                return self._cache[cache_key]["data"]
            return pd.DataFrame()

    def get_current_price(self, symbol: str) -> float:
        """Anlık fiyat."""
        try:
            ticker = self.exchange.get_ticker(symbol)
            return ticker.get("last", 0)
        except Exception as e:
            logger.error("Fiyat çekme hatası %s: %s", symbol, e)
            return 0

    def get_multi_timeframe(self, symbol: str,
                            timeframes: Optional[list] = None,
                            limit: int = 100) -> dict:
        """Birden fazla timeframe verisi çek."""
        if timeframes is None:
            timeframes = ["15m", "1h", "4h"]

        result = {}
        for tf in timeframes:
            result[tf] = self.get_ohlcv(symbol, tf, limit)
        return result

    def clear_cache(self):
        """Cache temizle."""
        self._cache.clear()
