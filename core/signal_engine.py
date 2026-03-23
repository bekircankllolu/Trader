"""
Sinyal motoru — tüm analiz katmanlarını birleştirerek sinyal üretir.
"""

import logging
from datetime import datetime
from analysis.market_regime import MarketRegime
from analysis.multi_timeframe import MultiTimeframeAnalysis
from analysis.confluence import ConfluenceAnalyzer
import config

logger = logging.getLogger(__name__)


class SignalEngine:
    """Ham sinyalleri birleştir, filtrele, karar ver."""

    def __init__(self):
        self.regime_detector = MarketRegime()
        self.mtf_analyzer = MultiTimeframeAnalysis()
        self.confluence = ConfluenceAnalyzer()

    def generate_signal(self, symbol: str, data: dict) -> dict:
        """
        Tüm analiz katmanlarını çalıştır ve sinyal üret.
        data: {"4h": df, "1h": df, "15m": df}

        Returns: {
            "symbol", "action", "direction", "confidence",
            "regime", "mtf", "confluence", "reason", "timestamp"
        }
        """
        # 1. Piyasa rejimi (1h verisiyle)
        regime = self.regime_detector.detect(data.get("1h", data.get("4h")))

        # 2. Çoklu zaman dilimi analizi
        mtf = self.mtf_analyzer.analyze(data)

        # 3. Confluence skoru
        confluence = self.confluence.calculate(
            data.get("4h"),
            data.get("1h"),
            data.get("15m"),
        )

        # 4. Filtreleme ve karar
        action, reason = self._decide(regime, mtf, confluence, symbol)

        signal = {
            "symbol": symbol,
            "action": action,
            "direction": confluence["direction"],
            "confidence": confluence["confidence"],
            "score": confluence["score"],
            "regime": regime,
            "mtf": mtf,
            "confluence": confluence,
            "reason": reason,
            "timestamp": datetime.utcnow().isoformat(),
        }

        if action != "WAIT":
            logger.info("SİNYAL: %s %s (güven=%.0f%%, skor=%d) — %s",
                         symbol, action, confluence["confidence"] * 100,
                         confluence["score"], reason)
        else:
            logger.debug("%s: WAIT — %s", symbol, reason)

        return signal

    def _decide(self, regime: dict, mtf: dict, confluence: dict,
                symbol: str) -> tuple:
        """Filtrele ve son kararı ver."""
        # Saati kontrol et
        now = datetime.utcnow()
        if now.hour in config.AVOID_HOURS_UTC:
            return "WAIT", "Düşük likidite saati (kaçın)"

        # Yüksek volatilite — dikkatli ol
        if regime["regime"] == "HIGH_VOLATILITY":
            # Confluence çok güçlüyse yine de gir (5+ skor)
            if abs(confluence["score"]) < 5:
                return "WAIT", "Yüksek volatilite, sinyal yeterince güçlü değil"

        # Range piyasa — işlem azalt
        if regime["regime"] == "RANGING":
            if abs(confluence["score"]) < 5:
                return "WAIT", "Yatay piyasa, güçlü sinyal bekleniyor"

        # Düşük volatilite — kırılım bekle
        if regime["regime"] == "LOW_VOLATILITY":
            return "WAIT", "Düşük volatilite, kırılım bekleniyor"

        # MTF uyumsuz
        if not mtf["aligned"]:
            return "WAIT", "Timeframe'ler çelişiyor"

        # Confluence kontrolü
        if confluence["direction"] == "LONG" and confluence["score"] >= 4:
            # MTF de long mu?
            if mtf["alignment"] == "BULLISH":
                return "LONG", f"Confluence {confluence['score']}/6, tüm TF uyumlu"

        if confluence["direction"] == "SHORT" and confluence["score"] <= -4:
            if mtf["alignment"] == "BEARISH":
                return "SHORT", f"Confluence {confluence['score']}/6, tüm TF uyumlu"

        return "WAIT", f"Yeterli confluence yok (skor={confluence['score']})"
