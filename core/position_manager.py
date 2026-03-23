"""
Pozisyon yönetimi — açık pozisyonları takip et, TP kademeli kapat, trailing stop.
"""

import logging
from core.risk_manager import RiskManager
from indicators.volatility import add_atr
import config

logger = logging.getLogger(__name__)


class PositionManager:
    """Açık pozisyonları yönet."""

    def __init__(self, exchange, risk_manager: RiskManager):
        self.exchange = exchange
        self.risk_manager = risk_manager
        self._tp1_hit = set()  # TP1 vurulan semboller
        self._tp2_hit = set()  # TP2 vurulan semboller

    def check_positions(self, market_data) -> list:
        """
        Tüm açık pozisyonları kontrol et:
        - Stop loss kontrolü
        - TP1, TP2, TP3 kontrol
        - Trailing stop güncelleme
        """
        positions = self.exchange.get_positions()
        actions = []

        for pos in positions:
            symbol = pos["symbol"]
            current_price = pos.get("current_price", 0)
            entry_price = pos.get("entry_price", 0)
            side = pos.get("side", "long")
            stop_loss = pos.get("stop_loss")
            take_profits = pos.get("take_profits", [])

            if not current_price or not entry_price:
                continue

            # Stop loss kontrolü
            if stop_loss:
                if side == "long" and current_price <= stop_loss:
                    actions.append(self._close_at_stop(symbol, pos))
                    continue
                elif side == "short" and current_price >= stop_loss:
                    actions.append(self._close_at_stop(symbol, pos))
                    continue

            # TP kontrolleri
            tp_action = self._check_take_profits(
                symbol, current_price, entry_price, side, take_profits, pos
            )
            if tp_action:
                actions.append(tp_action)

            # Trailing stop (TP2 sonrası)
            if symbol in self._tp2_hit:
                self._update_trailing_stop(symbol, current_price, side, market_data)

        return actions

    def _close_at_stop(self, symbol: str, pos: dict) -> dict:
        """Stop loss'ta kapat."""
        result = self.exchange.close_position(symbol)
        pnl = result.get("pnl", 0)
        self.risk_manager.record_trade_pnl(pnl)
        self._tp1_hit.discard(symbol)
        self._tp2_hit.discard(symbol)

        logger.warning("STOP LOSS: %s kapatıldı, PnL=%.4f USDT", symbol, pnl)
        return {"action": "STOP_LOSS", "symbol": symbol, "pnl": pnl}

    def _check_take_profits(self, symbol: str, current_price: float,
                            entry_price: float, side: str,
                            take_profits: list, pos: dict) -> dict:
        """Kademeli TP kontrolü."""
        if not take_profits or len(take_profits) < 3:
            return None

        tp1 = take_profits[0].get("price", 0) if isinstance(take_profits[0], dict) else take_profits[0]
        tp2 = take_profits[1].get("price", 0) if isinstance(take_profits[1], dict) else take_profits[1]
        tp3 = take_profits[2].get("price", 0) if isinstance(take_profits[2], dict) else take_profits[2]

        # TP1: %50 kapat, stop'u break-even'e taşı
        if symbol not in self._tp1_hit:
            hit = (side == "long" and current_price >= tp1) or \
                  (side == "short" and current_price <= tp1)
            if hit:
                amount = pos["amount"] * 0.5
                result = self.exchange.close_position(symbol, amount)
                pnl = result.get("pnl", 0)
                self.risk_manager.record_trade_pnl(pnl)
                self._tp1_hit.add(symbol)

                # Stop'u break-even'e taşı
                if hasattr(self.exchange, "positions") and symbol in self.exchange.positions:
                    self.exchange.positions[symbol]["stop_loss"] = entry_price

                logger.info("TP1 VURULDU: %s — %%50 kapatıldı, stop=break-even", symbol)
                return {"action": "TP1", "symbol": symbol, "pnl": pnl}

        # TP2: %30 kapat, trailing stop başlat
        if symbol not in self._tp2_hit and symbol in self._tp1_hit:
            hit = (side == "long" and current_price >= tp2) or \
                  (side == "short" and current_price <= tp2)
            if hit:
                amount = pos["amount"] * 0.6  # Kalan miktarın %60'ı (~orijinalin %30'u)
                result = self.exchange.close_position(symbol, amount)
                pnl = result.get("pnl", 0)
                self.risk_manager.record_trade_pnl(pnl)
                self._tp2_hit.add(symbol)

                logger.info("TP2 VURULDU: %s — %%30 kapatıldı, trailing stop aktif", symbol)
                return {"action": "TP2", "symbol": symbol, "pnl": pnl}

        # TP3: Kalan %20'yi kapat
        if symbol in self._tp2_hit:
            hit = (side == "long" and current_price >= tp3) or \
                  (side == "short" and current_price <= tp3)
            if hit:
                result = self.exchange.close_position(symbol)
                pnl = result.get("pnl", 0)
                self.risk_manager.record_trade_pnl(pnl)
                self._tp1_hit.discard(symbol)
                self._tp2_hit.discard(symbol)

                logger.info("TP3 VURULDU: %s — Pozisyon tamamen kapatıldı", symbol)
                return {"action": "TP3", "symbol": symbol, "pnl": pnl}

        return None

    def _update_trailing_stop(self, symbol: str, current_price: float,
                              side: str, market_data):
        """Trailing stop güncelle."""
        df = market_data.get_ohlcv(symbol, config.PRIMARY_TIMEFRAME, 20)
        if df.empty:
            return

        df = add_atr(df.copy())
        atr = df["atr"].iloc[-1]
        if not atr or atr <= 0:
            return

        positions = self.exchange.get_positions()
        for pos in positions:
            if pos["symbol"] == symbol and pos.get("stop_loss"):
                new_stop = self.risk_manager.trailing_stop_update(
                    pos["entry_price"], pos["stop_loss"],
                    current_price, side, atr,
                )
                if new_stop != pos["stop_loss"]:
                    if hasattr(self.exchange, "positions"):
                        self.exchange.positions[symbol]["stop_loss"] = new_stop
                    logger.info("Trailing stop güncellendi: %s → %.2f",
                                symbol, new_stop)
