"""
Gerçek Binance verisiyle backtest.
API key gerekmez — public OHLCV endpoint kullanır.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ccxt
import pandas as pd
import logging
from backtest.backtester import Backtester

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


def fetch_real_ohlcv(symbol: str, timeframe: str, limit: int = 1000) -> pd.DataFrame:
    """Binance'ten gerçek OHLCV verisi çek (public, API key gerekmez)."""
    exchange = ccxt.binance({"enableRateLimit": True})

    logger.info("Cekiliyor: %s %s (%d mum)...", symbol, timeframe, limit)

    all_data = []
    fetched = 0

    # Geriye dogru cek: simdi'den baslayip limit kadar mum
    # Her batch max 1000
    tf_ms = {"1m": 60000, "5m": 300000, "15m": 900000, "30m": 1800000,
             "1h": 3600000, "2h": 7200000, "4h": 14400000, "1d": 86400000}
    ms_per_candle = tf_ms.get(timeframe, 3600000)

    # Baslangic zamani: limit kadar geri git
    import time as _time
    end_ms = int(_time.time() * 1000)
    start_ms = end_ms - (limit * ms_per_candle)
    since = start_ms

    while fetched < limit:
        batch_limit = min(1000, limit - fetched)
        ohlcv = exchange.fetch_ohlcv(symbol, timeframe, since=since, limit=batch_limit)

        if not ohlcv:
            break

        all_data.extend(ohlcv)
        fetched += len(ohlcv)

        if len(ohlcv) < batch_limit:
            break

        # Sonraki batch icin son timestamp'ten devam
        since = ohlcv[-1][0] + 1

    df = pd.DataFrame(all_data, columns=["timestamp", "open", "high", "low", "close", "volume"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
    df.set_index("timestamp", inplace=True)
    df = df[~df.index.duplicated(keep="first")]

    logger.info("  -> %d mum alindi (%s - %s)", len(df),
                df.index[0].strftime("%Y-%m-%d"), df.index[-1].strftime("%Y-%m-%d"))
    return df


def run_backtest(symbol: str = "BTC/USDT", capital: float = 30.0):
    """Gerçek veriyle backtest çalıştır."""
    logger.info("=" * 60)
    logger.info("GERCEK VERI BACKTEST — %s", symbol)
    logger.info("Baslangic sermaye: %.2f USDT", capital)
    logger.info("=" * 60)

    # Veri cek: 4h=1500 (~8 ay), 1h=4000 (~5.5 ay), 15m=4000 (~41 gun)
    df_4h = fetch_real_ohlcv(symbol, "4h", limit=1500)
    df_1h = fetch_real_ohlcv(symbol, "1h", limit=4000)
    df_15m = fetch_real_ohlcv(symbol, "15m", limit=4000)

    # Backtest
    bt = Backtester()
    result = bt.run(df_4h, df_1h, df_15m, initial_capital=capital)

    if "error" in result:
        logger.error("Backtest hatasi: %s", result["error"])
        return result

    # Sonuclar
    logger.info("")
    logger.info("=" * 60)
    logger.info("BACKTEST SONUCLARI — %s", symbol)
    logger.info("=" * 60)
    logger.info("Veri araligi: %s → %s", df_1h.index[0].strftime("%Y-%m-%d"),
                df_1h.index[-1].strftime("%Y-%m-%d"))
    logger.info("-" * 40)
    logger.info("Toplam islem    : %d", result["total_trades"])
    logger.info("Kazanan         : %d", result.get("wins", 0))
    logger.info("Kaybeden        : %d", result.get("losses", 0))
    logger.info("Win rate        : %%%.1f", result["win_rate"])
    logger.info("-" * 40)
    logger.info("Toplam PnL      : %.4f USDT (%%%.1f)", result["total_pnl"],
                result.get("total_pnl_pct", 0))
    logger.info("Ort. kazanc     : %.4f USDT", result.get("avg_win", 0))
    logger.info("Ort. kayip      : %.4f USDT", result.get("avg_loss", 0))
    logger.info("Profit factor   : %.2f", result.get("profit_factor", 0))
    logger.info("-" * 40)
    logger.info("Max drawdown    : %%%.1f", result["max_drawdown_pct"])
    logger.info("Sharpe ratio    : %.2f", result["sharpe_ratio"])
    logger.info("Son sermaye     : %.2f USDT", result["final_capital"])
    logger.info("=" * 60)

    # Trade detaylari
    if result.get("trades"):
        logger.info("")
        logger.info("ISLEM DETAYLARI:")
        for i, t in enumerate(result["trades"], 1):
            emoji = "+" if t["pnl"] > 0 else "-"
            logger.info("  #%d %s %s | Giris: %.2f → Cikis: %.2f | PnL: %s%.4f | %s",
                        i, t["direction"], symbol,
                        t["entry"], t["exit"],
                        emoji, abs(t["pnl"]), t["reason"])

    return result


if __name__ == "__main__":
    symbol = sys.argv[1] if len(sys.argv) > 1 else "BTC/USDT"
    capital = float(sys.argv[2]) if len(sys.argv) > 2 else 30.0
    run_backtest(symbol, capital)
