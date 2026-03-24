"""
Strateji Motoru — "Trend Follower with Confluence"
Tüm katmanları birleştiren ana karar mekanizması.
"""

import logging
from data.market_data import MarketData
from core.signal_engine import SignalEngine
from core.risk_manager import RiskManager
from indicators.volatility import add_atr
import config

logger = logging.getLogger(__name__)


class StrategyEngine:
    """
    Ana strateji: Trend yönünde, momentum doğruladığında,
    hacim desteklediğinde gir.
    """

    def __init__(self, exchange):
        self.market_data = MarketData(exchange)
        self.signal_engine = SignalEngine()
        self.risk_manager = RiskManager()
        self.exchange = exchange

    def evaluate(self, symbol: str) -> dict:
        """
        Bir sembol için tam analiz yap ve işlem kararı ver.
        Returns: {
            "symbol", "action", "entry_price", "stop_loss",
            "take_profits", "position_size", "signal", ...
        }
        """
        # Çoklu timeframe verisi çek
        data = self.market_data.get_multi_timeframe(
            symbol,
            timeframes=[config.ENTRY_TIMEFRAME, config.PRIMARY_TIMEFRAME,
                        config.SECONDARY_TIMEFRAME],
        )

        # Sinyal üret
        signal = self.signal_engine.generate_signal(symbol, data)

        if signal["action"] == "WAIT":
            return {
                "symbol": symbol,
                "action": "WAIT",
                "signal": signal,
                "reason": signal["reason"],
            }

        # İşlem parametrelerini hesapla
        entry_price = self.market_data.get_current_price(symbol)
        if entry_price <= 0:
            return {"symbol": symbol, "action": "WAIT",
                    "reason": "Fiyat alınamadı"}

        # ATR hesapla (1h verisinden)
        df_1h = data.get(config.PRIMARY_TIMEFRAME)
        if df_1h is not None and not df_1h.empty:
            df_1h = add_atr(df_1h.copy())
            atr = df_1h["atr"].iloc[-1]
        else:
            atr = entry_price * 0.01  # Fallback: %1

        # Stop loss
        direction = signal["action"]
        stop_loss = self.risk_manager.calculate_stop_loss(
            entry_price, direction, atr
        )

        # Take profit (3 kademe)
        tp1, tp2, tp3 = self.risk_manager.calculate_take_profit(
            entry_price, stop_loss, direction
        )

        # Bakiye ve pozisyon boyutu
        balance = self.exchange.get_balance()
        capital = balance.get("free", 0)

        # Yeni pozisyon açılabilir mi?
        positions = self.exchange.get_positions()
        initial_capital = config.INITIAL_CAPITAL_TRY / config.TRY_USDT_RATE
        can_open, msg = self.risk_manager.can_open_position(
            len(positions), balance.get("total", 0), initial_capital
        )
        if not can_open:
            return {"symbol": symbol, "action": "WAIT",
                    "reason": msg, "signal": signal}

        position_size = self.risk_manager.calculate_position_size(
            capital, entry_price, stop_loss
        )

        return {
            "symbol": symbol,
            "action": direction,
            "entry_price": entry_price,
            "stop_loss": stop_loss,
            "take_profits": {"tp1": tp1, "tp2": tp2, "tp3": tp3},
            "position_size": round(position_size, 6),
            "atr": round(atr, 4),
            "signal": signal,
            "risk_reward": round(abs(tp2 - entry_price) / abs(entry_price - stop_loss), 2)
                          if abs(entry_price - stop_loss) > 0 else 0,
        }
