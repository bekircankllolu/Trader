"""
Exchange katmanı — Mock ve Real Binance bağlantısı.
USE_MOCK=True iken MockExchange kullanılır (API gerekmez).
"""

import time
import uuid
import logging
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from typing import Optional

logger = logging.getLogger(__name__)


class MockExchange:
    """
    Gerçek exchange API'sini taklit eden mock sınıf.
    Gerçekçi fiyat simülasyonu + emir yönetimi.
    """

    def __init__(self):
        self.balance = {"USDT": 30.0}  # ~1000 TL ≈ 30 USDT
        self.positions = {}
        self.orders = {}
        self.trade_history = []
        self.leverage_settings = {}

        # Simüle fiyatlar (başlangıç)
        self._base_prices = {
            "BTC/USDT": 67000.0,
            "ETH/USDT": 3400.0,
            "SOL/USDT": 145.0,
            "XAU/USD": 2318.0,
            "EUR/USD": 1.0949,
            "BNB/USDT": 385.0,
            "DOGE/USDT": 0.14,
            "AVAX/USDT": 35.0,
        }
        self._prices = dict(self._base_prices)
        self._price_history = {symbol: [] for symbol in self._base_prices}
        # Her sembol icin son 60 fiyati tut (sparkline icin)
        for symbol in self._base_prices:
            self._price_history[symbol] = [self._base_prices[symbol]] * 60
        self._tick_count = 0

        # OHLCV cache
        self._ohlcv_cache = {}

        logger.info("MockExchange başlatıldı — Bakiye: %.2f USDT", self.balance["USDT"])

    def _simulate_price_tick(self):
        """Her cagirida fiyatlari gercekci sekilde guncelle (random walk + trend)."""
        self._tick_count += 1
        for symbol in self._prices:
            volatility = 0.001  # %0.1 per tick
            trend = 0.00002    # hafif yukari trend
            change = np.random.normal(trend, volatility)
            self._prices[symbol] *= (1 + change)
            # Hassasiyet ayarla
            if self._prices[symbol] > 100:
                self._prices[symbol] = round(self._prices[symbol], 2)
            elif self._prices[symbol] > 1:
                self._prices[symbol] = round(self._prices[symbol], 4)
            else:
                self._prices[symbol] = round(self._prices[symbol], 6)
            # Sparkline history guncelle
            self._price_history[symbol].append(self._prices[symbol])
            if len(self._price_history[symbol]) > 60:
                self._price_history[symbol] = self._price_history[symbol][-60:]
        self._check_orders()

    def get_all_tickers(self) -> list:
        """Tum sembollerin fiyat ve degisim bilgisi."""
        self._simulate_price_tick()
        result = []
        for symbol, price in self._prices.items():
            history = self._price_history.get(symbol, [])
            old_price = history[0] if history else price
            change_pct = ((price - old_price) / old_price * 100) if old_price else 0
            result.append({
                "symbol": symbol,
                "price": price,
                "change_pct": round(change_pct, 2),
                "sparkline": history[-30:],
            })
        return result

    def get_balance(self) -> dict:
        """Hesap bakiyesini döndür."""
        self._simulate_price_tick()
        unrealized_pnl = self._calculate_unrealized_pnl()
        return {
            "total": round(self.balance["USDT"] + unrealized_pnl, 4),
            "free": round(self.balance["USDT"], 4),
            "used": round(unrealized_pnl, 4) if unrealized_pnl > 0 else 0,
            "unrealized_pnl": round(unrealized_pnl, 4),
        }

    def get_ticker(self, symbol: str) -> dict:
        """Anlık fiyat bilgisi."""
        self._simulate_price_tick()
        price = self._prices.get(symbol, 0)
        return {
            "symbol": symbol,
            "last": price,
            "bid": round(price * 0.9999, 2),
            "ask": round(price * 1.0001, 2),
            "timestamp": int(time.time() * 1000),
        }

    def fetch_ohlcv(self, symbol: str, timeframe: str = "1h",
                    limit: int = 100) -> pd.DataFrame:
        """
        Simüle OHLCV verisi üret.
        Gerçekçi mum verileri — trend + volatilite + hacim.
        """
        cache_key = f"{symbol}_{timeframe}_{limit}"
        if cache_key in self._ohlcv_cache:
            cached = self._ohlcv_cache[cache_key]
            if time.time() - cached["time"] < 60:
                return cached["data"]

        tf_minutes = self._timeframe_to_minutes(timeframe)
        base_price = self._prices.get(symbol, 50000)

        timestamps = []
        opens = []
        highs = []
        lows = []
        closes = []
        volumes = []

        now = datetime.utcnow()
        price = base_price * 0.97  # Biraz geriden başla

        for i in range(limit):
            ts = now - timedelta(minutes=tf_minutes * (limit - i))
            timestamps.append(int(ts.timestamp() * 1000))

            o = price
            # Gerçekçi mum hareketi
            vol = 0.005 * (tf_minutes / 60)  # Timeframe'e göre volatilite
            trend_bias = 0.0001 * (tf_minutes / 60)
            change = np.random.normal(trend_bias, vol)

            c = o * (1 + change)
            h = max(o, c) * (1 + abs(np.random.normal(0, vol * 0.5)))
            l = min(o, c) * (1 - abs(np.random.normal(0, vol * 0.5)))

            base_vol = 100 * (base_price / 1000)
            v = base_vol * (1 + abs(np.random.normal(0, 0.5)))

            opens.append(round(o, 2))
            highs.append(round(h, 2))
            lows.append(round(l, 2))
            closes.append(round(c, 2))
            volumes.append(round(v, 2))

            price = c

        df = pd.DataFrame({
            "timestamp": timestamps,
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": volumes,
        })
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
        df.set_index("timestamp", inplace=True)

        self._ohlcv_cache[cache_key] = {"data": df, "time": time.time()}
        return df

    def set_leverage(self, symbol: str, leverage: int):
        """Kaldıraç ayarla."""
        self.leverage_settings[symbol] = leverage
        logger.info("%s kaldıraç: %dx", symbol, leverage)

    def create_order(self, symbol: str, order_type: str, side: str,
                     amount: float, price: Optional[float] = None,
                     params: Optional[dict] = None) -> dict:
        """
        Emir oluştur (mock).
        order_type: 'market' veya 'limit'
        side: 'buy' veya 'sell'
        """
        self._simulate_price_tick()
        current_price = self._prices.get(symbol, 0)

        if order_type == "market":
            fill_price = current_price
        else:
            fill_price = price if price else current_price

        order_id = str(uuid.uuid4())[:8]
        leverage = self.leverage_settings.get(symbol, 1)

        order = {
            "id": order_id,
            "symbol": symbol,
            "type": order_type,
            "side": side,
            "amount": amount,
            "price": fill_price,
            "leverage": leverage,
            "status": "closed" if order_type == "market" else "open",
            "timestamp": int(time.time() * 1000),
            "params": params or {},
        }

        if order_type == "market":
            self._execute_fill(order)
        else:
            self.orders[order_id] = order

        logger.info("Emir oluşturuldu: %s %s %s %.4f @ %.2f",
                     side.upper(), symbol, order_type, amount, fill_price)
        return order

    def cancel_order(self, order_id: str, symbol: str = "") -> dict:
        """Emri iptal et."""
        if order_id in self.orders:
            self.orders[order_id]["status"] = "canceled"
            order = self.orders.pop(order_id)
            logger.info("Emir iptal edildi: %s", order_id)
            return order
        return {"error": "Order not found"}

    def get_positions(self) -> list:
        """Açık pozisyonları getir."""
        self._simulate_price_tick()
        result = []
        for symbol, pos in self.positions.items():
            current_price = self._prices.get(symbol, pos["entry_price"])
            if pos["side"] == "long":
                pnl = (current_price - pos["entry_price"]) * pos["amount"]
            else:
                pnl = (pos["entry_price"] - current_price) * pos["amount"]

            pnl *= pos.get("leverage", 1)
            pnl_pct = (pnl / (pos["entry_price"] * pos["amount"])) * 100

            result.append({
                **pos,
                "current_price": current_price,
                "unrealized_pnl": round(pnl, 4),
                "pnl_pct": round(pnl_pct, 2),
            })
        return result

    def close_position(self, symbol: str, amount: Optional[float] = None) -> dict:
        """Pozisyonu kapat (tamamen veya kısmen)."""
        if symbol not in self.positions:
            return {"error": "No position found"}

        pos = self.positions[symbol]
        close_amount = amount or pos["amount"]
        current_price = self._prices.get(symbol, pos["entry_price"])

        if pos["side"] == "long":
            pnl = (current_price - pos["entry_price"]) * close_amount
        else:
            pnl = (pos["entry_price"] - current_price) * close_amount

        pnl *= pos.get("leverage", 1)

        # Margin'i geri don + PnL ekle
        margin = (pos["entry_price"] * close_amount) / pos.get("leverage", 1)
        self.balance["USDT"] += margin + pnl

        if close_amount >= pos["amount"]:
            del self.positions[symbol]
        else:
            self.positions[symbol]["amount"] -= close_amount

        trade = {
            "symbol": symbol,
            "side": "close_" + pos["side"],
            "amount": close_amount,
            "entry_price": pos["entry_price"],
            "exit_price": current_price,
            "pnl": round(pnl, 4),
            "timestamp": int(time.time() * 1000),
        }
        self.trade_history.append(trade)

        logger.info("Pozisyon kapatıldı: %s PnL: %.4f USDT", symbol, pnl)
        return trade

    def _execute_fill(self, order: dict):
        """Market emri doldur — pozisyon aç veya kapat."""
        symbol = order["symbol"]
        side = order["side"]
        amount = order["amount"]
        price = order["price"]
        leverage = order["leverage"]

        # Mevcut pozisyon varsa ve ters yöndeyse kapat
        if symbol in self.positions:
            existing = self.positions[symbol]
            if (side == "buy" and existing["side"] == "short") or \
               (side == "sell" and existing["side"] == "long"):
                self.close_position(symbol, amount)
                return

        # Yeni pozisyon aç
        margin = (price * amount) / leverage
        if margin > self.balance["USDT"]:
            logger.warning("Yetersiz bakiye: %.2f gerekli, %.2f mevcut",
                           margin, self.balance["USDT"])
            return

        # Margin'i bakiyeden dus
        self.balance["USDT"] -= margin

        self.positions[symbol] = {
            "symbol": symbol,
            "side": "long" if side == "buy" else "short",
            "amount": amount,
            "entry_price": price,
            "leverage": leverage,
            "timestamp": int(time.time() * 1000),
            "stop_loss": order["params"].get("stopLoss"),
            "take_profits": order["params"].get("takeProfits", []),
        }

    def _calculate_unrealized_pnl(self) -> float:
        """Tüm açık pozisyonların toplam unrealized PnL."""
        total = 0
        for symbol, pos in self.positions.items():
            price = self._prices.get(symbol, pos["entry_price"])
            if pos["side"] == "long":
                total += (price - pos["entry_price"]) * pos["amount"] * pos.get("leverage", 1)
            else:
                total += (pos["entry_price"] - price) * pos["amount"] * pos.get("leverage", 1)
        return total

    def _check_orders(self):
        """Bekleyen limit emirleri kontrol et, dolması gerekenleri doldur."""
        filled = []
        for oid, order in self.orders.items():
            if order["status"] != "open":
                continue
            price = self._prices.get(order["symbol"], 0)
            if order["side"] == "buy" and price <= order["price"]:
                order["status"] = "closed"
                self._execute_fill(order)
                filled.append(oid)
            elif order["side"] == "sell" and price >= order["price"]:
                order["status"] = "closed"
                self._execute_fill(order)
                filled.append(oid)

        for oid in filled:
            self.orders.pop(oid, None)

    @staticmethod
    def _timeframe_to_minutes(tf: str) -> int:
        mapping = {"1m": 1, "5m": 5, "15m": 15, "30m": 30,
                   "1h": 60, "2h": 120, "4h": 240, "1d": 1440}
        return mapping.get(tf, 60)


class RealExchange:
    """
    Gerçek Binance Futures bağlantısı (ccxt).
    API anahtarları .env'den okunur.
    """

    def __init__(self, api_key: str, api_secret: str, testnet: bool = True):
        try:
            import ccxt
        except ImportError:
            raise ImportError("ccxt yüklü değil: pip install ccxt")

        config = {
            "apiKey": api_key,
            "secret": api_secret,
            "sandbox": testnet,
            "enableRateLimit": True,
            "options": {"defaultType": "future"},
        }
        self.exchange = ccxt.binance(config)
        logger.info("Binance %s bağlantısı kuruldu",
                     "testnet" if testnet else "mainnet")

    def get_balance(self) -> dict:
        try:
            balance = self.exchange.fetch_balance()
            usdt = balance.get("USDT", {})
            return {
                "total": usdt.get("total", 0) or 0,
                "free": usdt.get("free", 0) or 0,
                "used": usdt.get("used", 0) or 0,
                "unrealized_pnl": 0,
            }
        except Exception as e:
            logger.error("Binance get_balance hatasi: %s", e)
            return {"total": 0, "free": 0, "used": 0, "unrealized_pnl": 0}

    def get_ticker(self, symbol: str) -> dict:
        try:
            ticker = self.exchange.fetch_ticker(symbol)
            return {
                "symbol": symbol,
                "last": ticker["last"],
                "bid": ticker["bid"],
                "ask": ticker["ask"],
                "timestamp": ticker["timestamp"],
            }
        except Exception as e:
            logger.error("Binance get_ticker hatasi %s: %s", symbol, e)
            return {"symbol": symbol, "last": 0, "bid": 0, "ask": 0, "timestamp": 0}

    def get_all_tickers(self) -> list:
        """Tum izlenen sembollerin fiyat bilgisi."""
        result = []
        for symbol in getattr(config, "WATCH_PAIRS", config.TRADING_PAIRS):
            try:
                ticker = self.exchange.fetch_ticker(symbol)
                price = ticker.get("last", 0) or 0
                change_pct = ticker.get("percentage", 0) or 0
                result.append({
                    "symbol": symbol,
                    "price": price,
                    "change_pct": round(change_pct, 2),
                    "sparkline": [price],
                })
            except Exception as e:
                logger.error("Ticker hatasi %s: %s", symbol, e)
        return result

    def fetch_ohlcv(self, symbol: str, timeframe: str = "1h",
                    limit: int = 100) -> pd.DataFrame:
        try:
            ohlcv = self.exchange.fetch_ohlcv(symbol, timeframe, limit=limit)
            df = pd.DataFrame(ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"])
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
            df.set_index("timestamp", inplace=True)
            return df
        except Exception as e:
            logger.error("Binance fetch_ohlcv hatasi %s: %s", symbol, e)
            return pd.DataFrame()

    def set_leverage(self, symbol: str, leverage: int):
        try:
            market_symbol = symbol.replace("/", "")
            self.exchange.fapiPrivate_post_leverage({
                "symbol": market_symbol,
                "leverage": leverage,
            })
        except Exception as e:
            logger.error("Leverage ayarlama hatasi %s: %s", symbol, e)

    def create_order(self, symbol: str, order_type: str, side: str,
                     amount: float, price: Optional[float] = None,
                     params: Optional[dict] = None) -> dict:
        try:
            return self.exchange.create_order(symbol, order_type, side, amount,
                                              price, params or {})
        except Exception as e:
            logger.error("Emir olusturma hatasi %s: %s", symbol, e)
            return {"error": str(e)}

    def cancel_order(self, order_id: str, symbol: str = "") -> dict:
        try:
            return self.exchange.cancel_order(order_id, symbol)
        except Exception as e:
            logger.error("Emir iptal hatasi: %s", e)
            return {"error": str(e)}

    def get_positions(self) -> list:
        try:
            positions = self.exchange.fetch_positions()
            return [p for p in positions if float(p.get("contracts", 0)) > 0]
        except Exception as e:
            logger.error("Pozisyon getirme hatasi: %s", e)
            return []

    def close_position(self, symbol: str, amount: Optional[float] = None) -> dict:
        try:
            positions = self.get_positions()
            for pos in positions:
                if pos["symbol"] == symbol:
                    side = "sell" if pos["side"] == "long" else "buy"
                    close_amount = amount or float(pos["contracts"])
                    return self.create_order(symbol, "market", side, close_amount)
            return {"error": "No position found"}
        except Exception as e:
            logger.error("Pozisyon kapatma hatasi %s: %s", symbol, e)
            return {"error": str(e)}


def get_exchange():
    """Config'e göre mock veya real exchange döndür."""
    from config import USE_MOCK, API_KEY, API_SECRET, TESTNET

    if USE_MOCK or not API_KEY:
        logger.info("Mock Exchange kullanılıyor")
        return MockExchange()

    logger.info("Real Exchange (Binance) kullanılıyor")
    return RealExchange(API_KEY, API_SECRET, TESTNET)
