"""
Sinyal birleşim (confluence) skoru hesaplama.
6 sinyalin en az 4'ü aynı yönde olmalı.
"""

import logging
import pandas as pd
from indicators.trend import add_all_emas, add_macd
from indicators.momentum import add_rsi
from indicators.volume import add_volume_ma

logger = logging.getLogger(__name__)


class ConfluenceAnalyzer:
    """
    6 sinyal kaynağından confluence skoru hesaplar.
    Her sinyal: +1 (long), -1 (short), 0 (nötr)
    Toplam >= 4: LONG, <= -4: SHORT, diğer: WAIT
    """

    def calculate(self, data_4h: pd.DataFrame, data_1h: pd.DataFrame,
                  data_15m: pd.DataFrame) -> dict:
        """Confluence skoru hesapla."""
        signals = {}

        # TREND SİNYALLERİ (4h)
        if not data_4h.empty and len(data_4h) >= 50:
            signals["ema_trend_4h"] = self._ema_trend_signal(data_4h)
            signals["macd_4h"] = self._macd_signal(data_4h)
        else:
            signals["ema_trend_4h"] = 0
            signals["macd_4h"] = 0

        # MOMENTUM SİNYALLERİ (1h)
        if not data_1h.empty and len(data_1h) >= 50:
            signals["rsi_1h"] = self._rsi_signal(data_1h)
            signals["macd_1h"] = self._macd_signal(data_1h)
        else:
            signals["rsi_1h"] = 0
            signals["macd_1h"] = 0

        # GİRİŞ SİNYALLERİ (15m)
        if not data_15m.empty and len(data_15m) >= 50:
            signals["ema_cross_15m"] = self._ema_cross_signal(data_15m)
            signals["volume_confirm"] = self._volume_signal(data_15m)
        else:
            signals["ema_cross_15m"] = 0
            signals["volume_confirm"] = 0

        score = sum(signals.values())
        if score >= 4:
            direction = "LONG"
        elif score <= -4:
            direction = "SHORT"
        else:
            direction = "WAIT"

        confidence = abs(score) / 6.0

        result = {
            "direction": direction,
            "score": score,
            "signals": signals,
            "confidence": round(confidence, 2),
        }

        logger.info("Confluence: %s (skor=%d, güven=%.0f%%)",
                     direction, score, confidence * 100)
        return result

    def _ema_trend_signal(self, df: pd.DataFrame) -> int:
        """Fiyat EMA50'nin üstündeyse +1, altındaysa -1."""
        df = add_all_emas(df.copy())
        last = df.iloc[-1]
        if pd.isna(last.get("ema_trend")):
            return 0
        if last["close"] > last["ema_trend"]:
            return 1
        elif last["close"] < last["ema_trend"]:
            return -1
        return 0

    def _macd_signal(self, df: pd.DataFrame) -> int:
        """MACD histogram pozitifse +1, negatifse -1."""
        df = add_macd(df.copy())
        last = df.iloc[-1]
        if pd.isna(last.get("macd_hist")):
            return 0
        if last["macd_hist"] > 0:
            return 1
        elif last["macd_hist"] < 0:
            return -1
        return 0

    def _rsi_signal(self, df: pd.DataFrame) -> int:
        """RSI 50-70: +1, RSI 30-50: -1, diğer: 0."""
        from indicators.momentum import add_rsi as _add_rsi
        df = _add_rsi(df.copy())
        rsi = df["rsi"].iloc[-1]
        if pd.isna(rsi):
            return 0
        if 50 < rsi < 70:
            return 1
        elif 30 < rsi < 50:
            return -1
        return 0

    def _ema_cross_signal(self, df: pd.DataFrame) -> int:
        """EMA 9 > EMA 21 ise +1, tersi -1."""
        df = add_all_emas(df.copy())
        last = df.iloc[-1]
        if pd.isna(last.get("ema_fast")) or pd.isna(last.get("ema_slow")):
            return 0
        if last["ema_fast"] > last["ema_slow"]:
            return 1
        elif last["ema_fast"] < last["ema_slow"]:
            return -1
        return 0

    def _volume_signal(self, df: pd.DataFrame) -> int:
        """Son mum hacmi, 20 periyot ortalamasının 1.5x üstündeyse trende +1."""
        df = add_volume_ma(df.copy())
        last = df.iloc[-1]
        if pd.isna(last.get("volume_ratio")):
            return 0
        # Hangi yöne hacim destek veriyor — son mum yönüne bak
        if last["volume_ratio"] >= 1.5:
            if last["close"] > last["open"]:
                return 1
            elif last["close"] < last["open"]:
                return -1
        return 0
