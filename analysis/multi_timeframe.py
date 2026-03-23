"""
Çoklu Zaman Dilimi Analizi.

Hiyerarşi:
  4h → Trend yönünü belirle (BIG PICTURE)
  1h → Giriş bölgesini bul (SETUP)
  15m → Kesin giriş zamanını seç (TRIGGER)

Kural: Üst ve alt zaman dilimi çelişiyorsa → İŞLEM YAPMA.
"""

import logging
import pandas as pd
from indicators.trend import add_all_emas, add_macd, add_adx
from indicators.momentum import add_rsi
from indicators.volatility import add_atr

logger = logging.getLogger(__name__)


class MultiTimeframeAnalysis:
    """3 timeframe'i analiz edip uyum kontrolü yapar."""

    def analyze(self, data: dict) -> dict:
        """
        data: {"4h": df, "1h": df, "15m": df}
        Her timeframe'de trend yönü tespit et, çelişki kontrolü yap.
        """
        result = {}

        for tf, df in data.items():
            if df.empty or len(df) < 50:
                result[tf] = {"direction": 0, "strength": 0, "detail": "yetersiz veri"}
                continue
            result[tf] = self._analyze_timeframe(df, tf)

        # Uyum kontrolü
        directions = [r["direction"] for r in result.values() if r["direction"] != 0]

        if not directions:
            alignment = "NEUTRAL"
            aligned = False
        elif all(d > 0 for d in directions):
            alignment = "BULLISH"
            aligned = True
        elif all(d < 0 for d in directions):
            alignment = "BEARISH"
            aligned = True
        else:
            alignment = "CONFLICTING"
            aligned = False

        return {
            "timeframes": result,
            "alignment": alignment,
            "aligned": aligned,
            "recommendation": self._get_recommendation(alignment, result),
        }

    def _analyze_timeframe(self, df: pd.DataFrame, tf: str) -> dict:
        """Tek timeframe analizi."""
        df = df.copy()
        df = add_all_emas(df)
        df = add_macd(df)
        df = add_rsi(df)
        df = add_atr(df)

        last = df.iloc[-1]
        close = last["close"]

        # Trend yönü
        direction = 0
        reasons = []

        # EMA trend
        if not pd.isna(last.get("ema_trend", float("nan"))):
            if close > last["ema_trend"]:
                direction += 1
                reasons.append("fiyat > EMA50")
            else:
                direction -= 1
                reasons.append("fiyat < EMA50")

        # EMA cross
        if not pd.isna(last.get("ema_fast")) and not pd.isna(last.get("ema_slow")):
            if last["ema_fast"] > last["ema_slow"]:
                direction += 1
                reasons.append("EMA9 > EMA21")
            else:
                direction -= 1
                reasons.append("EMA9 < EMA21")

        # MACD
        if not pd.isna(last.get("macd_hist")):
            if last["macd_hist"] > 0:
                direction += 1
                reasons.append("MACD histogram +")
            else:
                direction -= 1
                reasons.append("MACD histogram -")

        # RSI
        rsi = last.get("rsi", 50)
        if not pd.isna(rsi):
            if rsi > 50:
                direction += 1
                reasons.append(f"RSI={rsi:.0f} > 50")
            elif rsi < 50:
                direction -= 1
                reasons.append(f"RSI={rsi:.0f} < 50")

        # Normalize: +1 (bullish) veya -1 (bearish) veya 0
        if direction > 0:
            norm_dir = 1
        elif direction < 0:
            norm_dir = -1
        else:
            norm_dir = 0

        return {
            "direction": norm_dir,
            "strength": abs(direction),
            "raw_score": direction,
            "reasons": reasons,
            "detail": f"{tf}: {'LONG' if norm_dir > 0 else 'SHORT' if norm_dir < 0 else 'NEUTRAL'} "
                      f"(skor={direction})",
        }

    def _get_recommendation(self, alignment: str, result: dict) -> str:
        if alignment == "BULLISH":
            return "LONG sinyalleri ara (tüm timeframe'ler uyumlu)"
        elif alignment == "BEARISH":
            return "SHORT sinyalleri ara (tüm timeframe'ler uyumlu)"
        elif alignment == "CONFLICTING":
            return "İŞLEM YAPMA — timeframe'ler çelişiyor"
        return "BEKLE — net sinyal yok"
