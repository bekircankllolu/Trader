"""
Slipaj koruması — spread ve slipaj kontrolü.
"""

import logging

logger = logging.getLogger(__name__)

MAX_SPREAD_PCT = 0.1   # Max %0.1 spread
MAX_SLIPPAGE_PCT = 0.05  # Max %0.05 slipaj


class SlippageGuard:
    """Slipaj ve spread kontrolü."""

    def check_spread(self, bid: float, ask: float) -> dict:
        """Spread makul mü?"""
        if bid <= 0 or ask <= 0:
            return {"ok": False, "reason": "Geçersiz fiyat"}

        spread = (ask - bid) / bid * 100

        if spread > MAX_SPREAD_PCT:
            logger.warning("Yüksek spread: %.3f%% (max=%.3f%%)",
                           spread, MAX_SPREAD_PCT)
            return {"ok": False, "spread_pct": spread,
                    "reason": f"Spread çok yüksek: %{spread:.3f}"}

        return {"ok": True, "spread_pct": round(spread, 4)}

    def check_slippage(self, expected_price: float,
                       fill_price: float) -> dict:
        """Gerçekleşen fiyat beklentiden ne kadar sapıyor?"""
        if expected_price <= 0:
            return {"ok": False, "reason": "Geçersiz fiyat"}

        slippage = abs(fill_price - expected_price) / expected_price * 100

        if slippage > MAX_SLIPPAGE_PCT:
            logger.warning("Yüksek slipaj: %.3f%% (max=%.3f%%)",
                           slippage, MAX_SLIPPAGE_PCT)
            return {"ok": False, "slippage_pct": slippage,
                    "reason": f"Slipaj çok yüksek: %{slippage:.3f}"}

        return {"ok": True, "slippage_pct": round(slippage, 4)}

    def pre_order_check(self, exchange, symbol: str) -> dict:
        """Emir öncesi spread kontrolü."""
        ticker = exchange.get_ticker(symbol)
        bid = ticker.get("bid", 0)
        ask = ticker.get("ask", 0)
        return self.check_spread(bid, ask)
