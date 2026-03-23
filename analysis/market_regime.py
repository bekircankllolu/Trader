"""
Piyasa rejimi tespiti — ADX + ATR bazlı.
Bot her döngüde piyasanın durumunu tespit eder.
"""

import logging
import pandas as pd
from indicators.trend import add_adx
from indicators.volatility import add_atr

logger = logging.getLogger(__name__)

REGIMES = {
    "TRENDING_UP": "Güçlü yükseliş trendi — Long odaklı",
    "TRENDING_DOWN": "Güçlü düşüş trendi — Short odaklı",
    "RANGING": "Yatay piyasa — İşlem sayısı azalt",
    "HIGH_VOLATILITY": "Yüksek volatilite — Stop genişlet, lot küçült",
    "LOW_VOLATILITY": "Düşük volatilite — Kırılım bekle",
}


class MarketRegime:
    """Piyasa rejimi tespiti."""

    def detect(self, df: pd.DataFrame) -> dict:
        """
        ADX > 25: Trend var
        ADX < 20: Range
        ATR > 20 periyot ATR ortalaması * 1.5: Yüksek volatilite
        +DI > -DI: Yükseliş trendi, tersi düşüş
        """
        if df.empty or len(df) < 50:
            return {"regime": "LOW_VOLATILITY", "description": REGIMES["LOW_VOLATILITY"],
                    "adx": 0, "atr_ratio": 0}

        df = add_adx(df.copy())
        df = add_atr(df.copy())

        adx = df["adx"].iloc[-1]
        adx_pos = df["adx_pos"].iloc[-1]
        adx_neg = df["adx_neg"].iloc[-1]
        atr = df["atr"].iloc[-1]
        atr_ma = df["atr"].rolling(20).mean().iloc[-1]

        # NaN kontrolü
        if pd.isna(adx) or pd.isna(atr) or pd.isna(atr_ma) or atr_ma == 0:
            return {"regime": "LOW_VOLATILITY", "description": REGIMES["LOW_VOLATILITY"],
                    "adx": 0, "atr_ratio": 0}

        atr_ratio = atr / atr_ma

        # Yüksek volatilite kontrolü
        if atr_ratio > 1.5:
            regime = "HIGH_VOLATILITY"
        # Trend var mı?
        elif adx > 25:
            if adx_pos > adx_neg:
                regime = "TRENDING_UP"
            else:
                regime = "TRENDING_DOWN"
        # Düşük ADX
        elif adx < 20:
            if atr_ratio < 0.7:
                regime = "LOW_VOLATILITY"
            else:
                regime = "RANGING"
        else:
            regime = "RANGING"

        result = {
            "regime": regime,
            "description": REGIMES[regime],
            "adx": round(adx, 2),
            "adx_pos": round(adx_pos, 2) if not pd.isna(adx_pos) else 0,
            "adx_neg": round(adx_neg, 2) if not pd.isna(adx_neg) else 0,
            "atr": round(atr, 4),
            "atr_ratio": round(atr_ratio, 2),
        }

        logger.info("Rejim: %s (ADX=%.1f, ATR ratio=%.2f)",
                     regime, adx, atr_ratio)
        return result
