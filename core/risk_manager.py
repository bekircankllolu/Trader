"""
Risk Yönetimi — En kritik modül.
"Kural 1: Para kaybetme. Kural 2: Kural 1'i unutma." — Warren Buffett
"""

import logging
from datetime import datetime, timedelta
import config

logger = logging.getLogger(__name__)


class RiskManager:
    """Pozisyon boyutu, stop loss, take profit, circuit breaker."""

    def __init__(self):
        self.daily_pnl = 0.0
        self.weekly_pnl = 0.0
        self.peak_balance = 0.0
        self.trade_log = []  # günlük/haftalık PnL takibi
        self._daily_reset = datetime.utcnow().date()
        iso = datetime.utcnow().isocalendar()
        self._weekly_reset = (iso[0], iso[1])  # (year, week) tuple — yil siniri fix

    def calculate_position_size(self, capital: float, entry: float,
                                stop_loss: float) -> float:
        """
        Fixed Risk: Pozisyon = (Sermaye * Risk%) / (Giriş - Stop)
        Max %33 tek pozisyona.
        """
        if entry == stop_loss:
            return 0

        risk_amount = capital * config.RISK_PER_TRADE
        risk_per_unit = abs(entry - stop_loss)
        position_size = risk_amount / risk_per_unit

        # Max kontrol: portföyün %33'ü
        max_size = (capital * 0.33) / entry
        result = min(position_size, max_size)

        logger.info("Pozisyon boyutu: %.6f (risk=%.2f USDT, entry=%.2f, stop=%.2f)",
                     result, risk_amount, entry, stop_loss)
        return result

    def calculate_stop_loss(self, entry: float, direction: str,
                            atr: float) -> float:
        """ATR tabanlı dinamik stop loss."""
        if direction.upper() == "LONG":
            sl = entry - (atr * config.ATR_STOP_MULTIPLIER)
        else:
            sl = entry + (atr * config.ATR_STOP_MULTIPLIER)
        return round(sl, 2)

    def calculate_take_profit(self, entry: float, stop_loss: float,
                              direction: str) -> tuple:
        """
        3 kademeli TP:
        TP1: %50 kapat — R:R = 1:1
        TP2: %30 kapat — R:R = 1:2
        TP3: %20 kapat — R:R = 1:3 (trailing stop ile)
        """
        risk = abs(entry - stop_loss)
        if risk <= 0:
            return (entry, entry, entry)

        if direction.upper() == "LONG":
            tp1 = entry + risk * 1.0
            tp2 = entry + risk * 2.0
            tp3 = entry + risk * 3.0
        else:
            tp1 = entry - risk * 1.0
            tp2 = entry - risk * 2.0
            tp3 = entry - risk * 3.0

        return (round(tp1, 2), round(tp2, 2), round(tp3, 2))

    def check_circuit_breakers(self, current_balance: float,
                               initial_balance: float) -> dict:
        """
        Devre kesiciler — bot otomatik durur.
        Günlük: %5, Haftalık: %10, Drawdown: %20
        """
        self._check_reset()

        # peak_balance ilk seferde initial_balance ile baslat
        if self.peak_balance <= 0:
            self.peak_balance = max(initial_balance, current_balance, 0.01)

        # Drawdown hesapla
        if current_balance > self.peak_balance:
            self.peak_balance = current_balance

        drawdown = 0
        if self.peak_balance > 0:
            drawdown = (self.peak_balance - current_balance) / self.peak_balance

        daily_loss = abs(self.daily_pnl) / initial_balance if self.daily_pnl < 0 else 0
        weekly_loss = abs(self.weekly_pnl) / initial_balance if self.weekly_pnl < 0 else 0

        result = {
            "daily_stop": daily_loss >= config.MAX_DAILY_LOSS_PCT,
            "weekly_stop": weekly_loss >= config.MAX_WEEKLY_LOSS_PCT,
            "drawdown_stop": drawdown >= config.MAX_DRAWDOWN_PCT,
            "should_stop": False,
            "reason": None,
            "daily_loss_pct": round(daily_loss * 100, 2),
            "weekly_loss_pct": round(weekly_loss * 100, 2),
            "drawdown_pct": round(drawdown * 100, 2),
        }

        if result["drawdown_stop"]:
            result["should_stop"] = True
            result["reason"] = f"MAX DRAWDOWN: %{drawdown*100:.1f} >= %{config.MAX_DRAWDOWN_PCT*100}"
        elif result["weekly_stop"]:
            result["should_stop"] = True
            result["reason"] = f"Haftalık kayıp limiti: %{weekly_loss*100:.1f}"
        elif result["daily_stop"]:
            result["should_stop"] = True
            result["reason"] = f"Günlük kayıp limiti: %{daily_loss*100:.1f}"

        if result["should_stop"]:
            logger.warning("CIRCUIT BREAKER: %s", result["reason"])

        return result

    def record_trade_pnl(self, pnl: float):
        """İşlem PnL'ini kaydet."""
        self.daily_pnl += pnl
        self.weekly_pnl += pnl
        self.trade_log.append({
            "pnl": pnl,
            "timestamp": datetime.utcnow().isoformat(),
        })

    def trailing_stop_update(self, entry_price: float, stop_loss: float,
                             current_price: float, direction: str,
                             atr: float) -> float:
        """
        TP2'ye ulaşıldıktan sonra trailing stop.
        Fiyat yeni zirve/dip yaptığında stop ATR kadar taşınır.
        """
        if direction.upper() == "LONG":
            new_stop = current_price - (atr * config.ATR_STOP_MULTIPLIER)
            return max(stop_loss, round(new_stop, 2))
        else:
            new_stop = current_price + (atr * config.ATR_STOP_MULTIPLIER)
            return min(stop_loss, round(new_stop, 2))

    def can_open_position(self, open_positions,
                          current_balance: float,
                          initial_balance: float) -> tuple:
        """Yeni pozisyon açılabilir mi?"""
        # list veya int gelebilir — her ikisini de handle et
        count = len(open_positions) if isinstance(open_positions, list) else int(open_positions)
        if count >= config.MAX_OPEN_POSITIONS:
            return False, f"Max pozisyon sayısı ({config.MAX_OPEN_POSITIONS}) doldu"

        cb = self.check_circuit_breakers(current_balance, initial_balance)
        if cb["should_stop"]:
            return False, cb["reason"]

        return True, "OK"

    def _check_reset(self):
        """Günlük/haftalık PnL sıfırlama."""
        today = datetime.utcnow().date()
        iso = datetime.utcnow().isocalendar()
        week = (iso[0], iso[1])

        if today != self._daily_reset:
            self.daily_pnl = 0.0
            self._daily_reset = today

        if week != self._weekly_reset:
            self.weekly_pnl = 0.0
            self._weekly_reset = week
