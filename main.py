"""
Trading Bot — Ana giriş noktası.
Mock modda simülasyon, API geldiğinde gerçek trading.
"""

import sys
import os
import time
import logging

# Proje kök dizinini path'e ekle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from monitor.logger import setup_logger
setup_logger()

import config
from core.exchange import get_exchange
from core.strategy import StrategyEngine
from core.risk_manager import RiskManager
from core.position_manager import PositionManager
from data.market_data import MarketData
from execution.order_manager import OrderManager
from execution.slippage_guard import SlippageGuard
from monitor.dashboard import Dashboard
from monitor.telegram_bot import TelegramNotifier

logger = logging.getLogger("trading_bot")


class TradingBot:
    """Ana trading bot sınıfı."""

    def __init__(self):
        logger.info("=" * 50)
        logger.info("TRADING BOT BASLATILIYOR")
        logger.info("Mod: %s", "MOCK" if config.USE_MOCK else "LIVE")
        logger.info("=" * 50)

        # Bileşenleri başlat
        self.exchange = get_exchange()
        self.strategy = StrategyEngine(self.exchange)
        self.risk_manager = self.strategy.risk_manager
        self.market_data = MarketData(self.exchange)
        self.order_manager = OrderManager(self.exchange)
        self.slippage_guard = SlippageGuard()
        self.position_manager = PositionManager(self.exchange, self.risk_manager)
        self.dashboard = Dashboard(self.exchange, self.risk_manager)
        self.telegram = TelegramNotifier()

        self.running = True
        self.cycle_count = 0

    def run(self):
        """Ana döngü."""
        logger.info("Bot çalışıyor... (Ctrl+C ile durdur)")

        # Başlangıç bakiyesi
        balance = self.exchange.get_balance()
        initial_balance = balance.get("total", 30.0)
        logger.info("Baslangic bakiye: %.2f USDT", initial_balance)

        while self.running:
            try:
                self.cycle_count += 1
                signals = {}

                # 1. Circuit breaker kontrolü
                balance = self.exchange.get_balance()
                cb = self.risk_manager.check_circuit_breakers(
                    balance.get("total", 0), initial_balance
                )
                if cb["should_stop"]:
                    logger.warning("CIRCUIT BREAKER: %s", cb["reason"])
                    self.telegram.notify_circuit_breaker(cb["reason"])
                    self.dashboard.render(signals)
                    time.sleep(60)
                    continue

                # 2. Açık pozisyonları kontrol et
                actions = self.position_manager.check_positions(self.market_data)
                for action in actions:
                    self.dashboard.update_stats(action)
                    if action["action"] == "STOP_LOSS":
                        self.telegram.notify_position_closed(
                            action["symbol"], action["pnl"], "Stop Loss"
                        )
                    elif action["action"] in ("TP1", "TP2", "TP3"):
                        self.telegram.notify_position_closed(
                            action["symbol"], action["pnl"], action["action"]
                        )

                # 3. Her çift için strateji değerlendir
                for symbol in config.TRADING_PAIRS:
                    try:
                        result = self.strategy.evaluate(symbol)
                        signals[symbol] = result

                        if result["action"] in ("LONG", "SHORT"):
                            # Slipaj kontrolü
                            spread_check = self.slippage_guard.pre_order_check(
                                self.exchange, symbol
                            )
                            if not spread_check["ok"]:
                                logger.warning("%s spread yüksek, atlanıyor", symbol)
                                continue

                            # Pozisyon aç
                            order_result = self.order_manager.open_position(
                                symbol=symbol,
                                direction=result["action"],
                                position_size=result["position_size"],
                                entry_price=result["entry_price"],
                                stop_loss=result["stop_loss"],
                                take_profits=result["take_profits"],
                            )
                            self.telegram.notify_position_opened(order_result)

                    except Exception as e:
                        logger.error("Strateji hatası %s: %s", symbol, e)

                # 4. Dashboard güncelle
                self.dashboard.render(signals)

                # 5. Döngü aralığı
                # Mock: hızlı iterasyon, Real: 1 dakika
                if config.USE_MOCK:
                    time.sleep(3)
                else:
                    time.sleep(60)

            except KeyboardInterrupt:
                self.stop()
            except Exception as e:
                logger.error("Ana döngü hatası: %s", e, exc_info=True)
                time.sleep(10)

    def stop(self):
        """Botu durdur."""
        self.running = False
        logger.info("Bot durduruluyor...")

        # Özet
        balance = self.exchange.get_balance()
        logger.info("Son bakiye: %.2f USDT", balance.get("total", 0))
        logger.info("Toplam döngü: %d", self.cycle_count)
        logger.info("Bot durduruldu.")

    def run_backtest(self):
        """Backtest modu."""
        from backtest.backtester import Backtester

        logger.info("BACKTEST MODU")
        bt = Backtester()

        # Mock veri üret (her timeframe için)
        df_4h = self.exchange.fetch_ohlcv("BTC/USDT", "4h", 500)
        df_1h = self.exchange.fetch_ohlcv("BTC/USDT", "1h", 2000)
        df_15m = self.exchange.fetch_ohlcv("BTC/USDT", "15m", 2000)

        result = bt.run(df_4h, df_1h, df_15m, initial_capital=30.0)

        if "error" in result:
            logger.error("Backtest hatası: %s", result["error"])
            return

        logger.info("=" * 50)
        logger.info("BACKTEST SONUCLARI")
        logger.info("=" * 50)
        logger.info("Toplam islem: %d", result["total_trades"])
        logger.info("Win rate: %%%.1f", result["win_rate"])
        logger.info("Toplam PnL: %.4f USDT (%%%.1f)", result["total_pnl"],
                     result.get("total_pnl_pct", 0))
        logger.info("Max drawdown: %%%.1f", result["max_drawdown_pct"])
        logger.info("Sharpe ratio: %.2f", result["sharpe_ratio"])
        logger.info("Profit factor: %.2f", result.get("profit_factor", 0))
        logger.info("Son sermaye: %.2f USDT", result["final_capital"])

        return result


def main():
    """Giris noktasi."""
    mode = sys.argv[1] if len(sys.argv) > 1 else "web"

    if mode == "backtest":
        bot = TradingBot()
        bot.run_backtest()
    elif mode == "terminal":
        bot = TradingBot()
        try:
            bot.run()
        except KeyboardInterrupt:
            bot.stop()
    else:
        # Web dashboard (varsayilan)
        from web.app import start
        logger.info("Web dashboard baslatiliyor...")
        start()


if __name__ == "__main__":
    main()
