"""
Emir yönetimi — gönderme, değiştirme, iptal.
"""

import logging
from typing import Optional
import config

logger = logging.getLogger(__name__)


class OrderManager:
    """Emir gönder, takip et, güncelle."""

    def __init__(self, exchange):
        self.exchange = exchange
        self.pending_orders = {}

    def open_position(self, symbol: str, direction: str,
                      position_size: float, entry_price: float,
                      stop_loss: float, take_profits: dict) -> dict:
        """
        Pozisyon aç: market emir + SL/TP parametreleri.
        direction: "LONG" veya "SHORT"
        """
        side = "buy" if direction == "LONG" else "sell"

        # Kaldıraç ayarla
        self.exchange.set_leverage(symbol, config.LEVERAGE)

        # Market emir gönder
        params = {
            "stopLoss": stop_loss,
            "takeProfits": [
                {"price": take_profits["tp1"], "amount_pct": 0.50},
                {"price": take_profits["tp2"], "amount_pct": 0.30},
                {"price": take_profits["tp3"], "amount_pct": 0.20},
            ],
        }

        order = self.exchange.create_order(
            symbol=symbol,
            order_type="market",
            side=side,
            amount=position_size,
            params=params,
        )

        logger.info(
            "POZİSYON AÇILDI: %s %s %.6f @ %.2f | SL=%.2f | TP1=%.2f TP2=%.2f TP3=%.2f",
            direction, symbol, position_size, entry_price,
            stop_loss, take_profits["tp1"], take_profits["tp2"], take_profits["tp3"],
        )

        return {
            "order": order,
            "symbol": symbol,
            "direction": direction,
            "size": position_size,
            "entry": entry_price,
            "stop_loss": stop_loss,
            "take_profits": take_profits,
        }

    def close_position(self, symbol: str,
                       amount: Optional[float] = None,
                       reason: str = "") -> dict:
        """Pozisyonu kapat."""
        result = self.exchange.close_position(symbol, amount)
        logger.info("POZİSYON KAPATILDI: %s %s — %s",
                     symbol, reason, result)
        return result

    def update_stop_loss(self, symbol: str, new_stop: float):
        """Stop loss güncelle (trailing stop için)."""
        # Mock'ta positions dict'inde güncellenir
        positions = self.exchange.get_positions()
        for pos in positions:
            if pos.get("symbol") == symbol:
                if hasattr(self.exchange, "positions"):
                    self.exchange.positions[symbol]["stop_loss"] = new_stop
                logger.info("%s stop loss güncellendi: %.2f", symbol, new_stop)
                return True
        return False

    def cancel_all_orders(self, symbol: str = ""):
        """Tüm bekleyen emirleri iptal et."""
        if hasattr(self.exchange, "orders"):
            to_cancel = [oid for oid, o in self.exchange.orders.items()
                         if not symbol or o["symbol"] == symbol]
            for oid in to_cancel:
                self.exchange.cancel_order(oid, symbol)
            logger.info("%d emir iptal edildi", len(to_cancel))
