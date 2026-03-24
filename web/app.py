"""
Web Dashboard — Flask backend.
APEX.TRADER style arayuz.
"""

import sys
import os
import threading
import time
import logging
from datetime import datetime
from flask import Flask, render_template, jsonify, request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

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
from monitor.telegram_bot import TelegramNotifier

logger = logging.getLogger("trading_bot")

app = Flask(__name__,
            template_folder=os.path.join(os.path.dirname(__file__), "templates"),
            static_folder=os.path.join(os.path.dirname(__file__), "static"))


class BotState:
    """Bot durumunu tutan global state — thread-safe."""

    def __init__(self):
        self._lock = threading.Lock()

        self.exchange = get_exchange()
        self.strategy = StrategyEngine(self.exchange)
        self.risk_manager = self.strategy.risk_manager
        self.market_data = MarketData(self.exchange)
        self.order_manager = OrderManager(self.exchange)
        self.slippage_guard = SlippageGuard()
        self.position_manager = PositionManager(self.exchange, self.risk_manager)
        self.telegram = TelegramNotifier()

        self.bot_active = False  # Bot acik/kapali
        self.signals = {}
        self.last_update = None
        self.cycle_count = 0
        self.initial_balance_try = config.INITIAL_CAPITAL_TRY
        self.initial_balance_usdt = config.INITIAL_CAPITAL_TRY / config.TRY_USDT_RATE
        self.trade_history = []
        self.equity_curve = [self.initial_balance_usdt]
        self.active_strategy = config.ACTIVE_STRATEGY

        # Istatistikler
        self.total_trades = 0
        self.wins = 0
        self.losses = 0
        self.total_pnl = 0.0
        self.best_trade = 0.0
        self.worst_trade = 0.0

    def record_trade(self, result: dict):
        pnl = result.get("pnl", 0)
        with self._lock:
            self.total_trades += 1
            self.total_pnl += pnl
            if pnl > 0:
                self.wins += 1
            else:
                self.losses += 1
            self.best_trade = max(self.best_trade, pnl)
            self.worst_trade = min(self.worst_trade, pnl)
            self.trade_history.append({
                "action": result.get("action", ""),
                "symbol": result.get("symbol", ""),
                "pnl": round(pnl, 4),
                "time": datetime.utcnow().strftime("%H:%M:%S"),
            })
            if len(self.trade_history) > 100:
                self.trade_history = self.trade_history[-100:]

    def get_snapshot(self) -> dict:
        """Thread-safe snapshot of mutable state."""
        with self._lock:
            return {
                "total_trades": self.total_trades,
                "wins": self.wins,
                "losses": self.losses,
                "total_pnl": self.total_pnl,
                "best_trade": self.best_trade,
                "worst_trade": self.worst_trade,
                "trade_history": list(self.trade_history),
                "equity_curve": list(self.equity_curve),
                "signals": dict(self.signals),
                "bot_active": self.bot_active,
                "cycle_count": self.cycle_count,
                "last_update": self.last_update,
            }

    def update_equity(self, value: float):
        with self._lock:
            self.equity_curve.append(round(value, 4))
            if len(self.equity_curve) > 500:
                self.equity_curve = self.equity_curve[-500:]

    def update_signals(self, symbol: str, signal: dict):
        with self._lock:
            self.signals[symbol] = signal


bot = BotState()


def bot_loop():
    """Arka planda calisan bot dongusu."""
    logger.info("Bot dongusu baslatildi")

    while True:
        try:
            if not bot.bot_active:
                time.sleep(1)
                continue

            bot.cycle_count += 1

            # Bakiye
            balance = bot.exchange.get_balance()

            # Circuit breaker
            cb = bot.risk_manager.check_circuit_breakers(
                balance.get("total", 0), bot.initial_balance_usdt
            )
            if cb["should_stop"]:
                logger.warning("CIRCUIT BREAKER: %s", cb["reason"])
                bot.bot_active = False
                time.sleep(5)
                continue

            # Pozisyon kontrol
            actions = bot.position_manager.check_positions(bot.market_data)
            for action in actions:
                bot.record_trade(action)

            # Sinyal uret
            for symbol in config.TRADING_PAIRS:
                try:
                    result = bot.strategy.evaluate(symbol)
                    bot.update_signals(symbol, result)

                    if result["action"] in ("LONG", "SHORT"):
                        # Duplicate position guard
                        if hasattr(bot.exchange, "positions") and symbol in bot.exchange.positions:
                            logger.info("Zaten acik pozisyon var: %s, skip", symbol)
                            continue

                        spread_check = bot.slippage_guard.pre_order_check(
                            bot.exchange, symbol
                        )
                        if not spread_check["ok"]:
                            continue

                        bot.order_manager.open_position(
                            symbol=symbol,
                            direction=result["action"],
                            position_size=result["position_size"],
                            entry_price=result["entry_price"],
                            stop_loss=result["stop_loss"],
                            take_profits=result["take_profits"],
                        )
                except Exception as e:
                    logger.error("Strateji hatasi %s: %s", symbol, e)

            # Equity curve guncelle
            bot.update_equity(balance.get("total", bot.initial_balance_usdt))

            bot.last_update = datetime.utcnow().strftime("%H:%M:%S")

            time.sleep(3)

        except Exception as e:
            logger.error("Bot dongu hatasi: %s", e, exc_info=True)
            time.sleep(5)


# --- ROUTES ---

@app.route("/")
def index():
    return render_template("dashboard.html")


@app.route("/api/status")
def api_status():
    """Ana veri endpoint — thread-safe snapshot kullanir."""
    try:
        balance = bot.exchange.get_balance()
    except Exception as e:
        logger.error("Balance hatasi: %s", e)
        balance = {"total": 0, "free": 0, "unrealized_pnl": 0}

    try:
        positions = bot.exchange.get_positions()
    except Exception as e:
        logger.error("Positions hatasi: %s", e)
        positions = []

    cb = bot.risk_manager.check_circuit_breakers(
        balance.get("total", 0), bot.initial_balance_usdt
    )

    # Tickers (tum piyasalar)
    try:
        tickers = bot.exchange.get_all_tickers()
    except Exception as e:
        logger.error("Tickers hatasi: %s", e)
        tickers = []

    # Thread-safe snapshot
    snap = bot.get_snapshot()

    # Sinyaller
    signals_data = []
    for sym, sig in snap["signals"].items():
        signal_info = sig.get("signal", {})
        signals_data.append({
            "symbol": sym,
            "action": sig.get("action", "WAIT"),
            "score": signal_info.get("score", 0),
            "confidence": signal_info.get("confidence", 0),
            "reason": sig.get("reason", signal_info.get("reason", "")),
            "regime": signal_info.get("regime", {}).get("regime", ""),
        })

    # Pozisyonlar
    pos_data = []
    for p in positions:
        pos_data.append({
            "symbol": p["symbol"],
            "side": p["side"],
            "entry_price": p.get("entry_price", 0),
            "current_price": p.get("current_price", 0),
            "amount": p.get("amount", 0),
            "pnl": p.get("unrealized_pnl", 0),
            "pnl_pct": p.get("pnl_pct", 0),
        })

    win_rate = (snap["wins"] / snap["total_trades"] * 100) if snap["total_trades"] > 0 else 0
    total_usdt = balance.get("total", 0)
    total_try = total_usdt * config.TRY_USDT_RATE
    daily_pnl_usdt = bot.risk_manager.daily_pnl
    daily_pnl_try = daily_pnl_usdt * config.TRY_USDT_RATE

    return jsonify({
        "balance": {
            "total_usdt": round(total_usdt, 4),
            "total_try": round(total_try, 2),
            "free": round(balance.get("free", 0), 4),
            "unrealized_pnl": round(balance.get("unrealized_pnl", 0), 4),
            "initial_try": bot.initial_balance_try,
        },
        "daily_pnl": {
            "usdt": round(daily_pnl_usdt, 4),
            "try": round(daily_pnl_try, 2),
            "pct": round(daily_pnl_usdt / bot.initial_balance_usdt * 100, 2) if bot.initial_balance_usdt else 0,
        },
        "tickers": tickers,
        "positions": pos_data,
        "signals": signals_data,
        "stats": {
            "total_trades": snap["total_trades"],
            "wins": snap["wins"],
            "losses": snap["losses"],
            "win_rate": round(win_rate, 1),
            "total_pnl": round(snap["total_pnl"], 4),
            "best_trade": round(snap["best_trade"], 4),
            "worst_trade": round(snap["worst_trade"], 4),
        },
        "circuit_breaker": {
            "active": cb["should_stop"],
            "reason": cb.get("reason", ""),
            "daily_loss": cb["daily_loss_pct"],
            "weekly_loss": cb["weekly_loss_pct"],
            "drawdown": cb["drawdown_pct"],
        },
        "equity_curve": snap["equity_curve"][-100:],
        "trade_history": snap["trade_history"][-20:],
        "settings": {
            "strategy": bot.active_strategy,
            "capital_try": bot.initial_balance_try,
            "risk_per_trade": config.RISK_PER_TRADE * 100,
            "stop_loss_mult": config.ATR_STOP_MULTIPLIER,
            "take_profit_mult": config.ATR_TP_MULTIPLIER,
            "leverage": config.LEVERAGE,
        },
        "meta": {
            "bot_active": snap["bot_active"],
            "mode": "MOCK" if config.USE_MOCK else "LIVE",
            "cycle": snap["cycle_count"],
            "last_update": snap["last_update"],
            "pairs": config.TRADING_PAIRS,
            "time": datetime.utcnow().strftime("%H:%M:%S"),
        },
    })


@app.route("/api/bot/toggle", methods=["POST"])
def toggle_bot():
    """Bot ac/kapat."""
    bot.bot_active = not bot.bot_active
    status = "aktif" if bot.bot_active else "durduruldu"
    logger.info("Bot %s", status)
    return jsonify({"active": bot.bot_active, "status": status})


@app.route("/api/reset", methods=["POST"])
def reset_stats():
    """Istatistikleri sifirla."""
    with bot._lock:
        bot.total_trades = 0
        bot.wins = 0
        bot.losses = 0
        bot.total_pnl = 0.0
        bot.best_trade = 0.0
        bot.worst_trade = 0.0
        bot.trade_history = []
        bot.equity_curve = [bot.initial_balance_usdt]
    bot.risk_manager.daily_pnl = 0.0
    bot.risk_manager.weekly_pnl = 0.0
    logger.info("Istatistikler sifirlandi")
    return jsonify({"ok": True})


@app.route("/api/settings", methods=["POST"])
def update_settings():
    """Strateji ayarlarini guncelle."""
    data = request.json or {}

    if "strategy" in data:
        val = data["strategy"]
        if val in config.STRATEGY_TYPES:
            bot.active_strategy = val
            config.ACTIVE_STRATEGY = val

    if "capital_try" in data:
        try:
            val = float(data["capital_try"])
            if val > 0:
                bot.initial_balance_try = val
                config.INITIAL_CAPITAL_TRY = val
        except (ValueError, TypeError):
            pass

    if "risk_per_trade" in data:
        try:
            val = float(data["risk_per_trade"])
            if 0 < val <= 10:
                config.RISK_PER_TRADE = val / 100
        except (ValueError, TypeError):
            pass

    if "stop_loss" in data:
        try:
            val = float(data["stop_loss"])
            if 0 < val <= 10:
                config.ATR_STOP_MULTIPLIER = val
        except (ValueError, TypeError):
            pass

    if "take_profit" in data:
        try:
            val = float(data["take_profit"])
            if 0 < val <= 20:
                config.ATR_TP_MULTIPLIER = val
        except (ValueError, TypeError):
            pass

    return jsonify({"ok": True})


def start():
    """Web sunucusu + bot baslat."""
    bot_thread = threading.Thread(target=bot_loop, daemon=True)
    bot_thread.start()

    logger.info("Web dashboard: http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)


if __name__ == "__main__":
    start()
