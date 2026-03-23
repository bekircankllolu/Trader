"""
Strateji parametre optimizasyonu.
Farkli ATR multiplier, confluence esigi ve TP oranlarini test eder.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import logging
import itertools
import config
from backtest.run_real_backtest import fetch_real_ohlcv
from backtest.backtester import Backtester

logging.basicConfig(
    level=logging.WARNING,  # Sadece sonuclari goster
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def run_optimizer(symbol: str = "BTC/USDT"):
    """Parametre grid search."""
    logger.info("Veri cekiliyor...")
    df_4h = fetch_real_ohlcv(symbol, "4h", limit=1500)
    df_1h = fetch_real_ohlcv(symbol, "1h", limit=4000)
    df_15m = fetch_real_ohlcv(symbol, "15m", limit=4000)
    logger.info("Veri hazir. Optimizasyon basliyor...\n")

    # Test edilecek parametreler
    atr_stop_multipliers = [1.0, 1.25, 1.5, 2.0]
    atr_tp_multipliers = [2.0, 2.5, 3.0]  # TP3 = risk * bu deger
    confluence_thresholds = [3, 4, 5]

    combos = list(itertools.product(
        atr_stop_multipliers, atr_tp_multipliers, confluence_thresholds
    ))
    logger.info("Toplam %d kombinasyon test edilecek\n", len(combos))

    results = []
    original_stop = config.ATR_STOP_MULTIPLIER
    original_tp = config.ATR_TP_MULTIPLIER

    for i, (atr_stop, atr_tp, conf_threshold) in enumerate(combos, 1):
        # Parametreleri gecici degistir
        config.ATR_STOP_MULTIPLIER = atr_stop
        config.ATR_TP_MULTIPLIER = atr_tp

        # Backtester'a confluence threshold'u gecmek icin
        # confluence esigini monkey-patch
        bt = Backtester()
        original_calc = bt.confluence.calculate

        def patched_calculate(d4h, d1h, d15m, _thresh=conf_threshold, _orig=original_calc):
            result = _orig(d4h, d1h, d15m)
            # Esigi degistir
            score = result["score"]
            if score >= _thresh:
                result["direction"] = "LONG"
            elif score <= -_thresh:
                result["direction"] = "SHORT"
            else:
                result["direction"] = "WAIT"
            result["confidence"] = abs(score) / 6.0
            return result

        bt.confluence.calculate = patched_calculate

        result = bt.run(df_4h.copy(), df_1h.copy(), df_15m.copy(), initial_capital=30.0)

        if "error" in result:
            continue

        record = {
            "atr_stop": atr_stop,
            "atr_tp": atr_tp,
            "conf_threshold": conf_threshold,
            "trades": result["total_trades"],
            "win_rate": result["win_rate"],
            "total_pnl": result["total_pnl"],
            "pnl_pct": result.get("total_pnl_pct", 0),
            "profit_factor": result.get("profit_factor", 0),
            "max_dd": result["max_drawdown_pct"],
            "sharpe": result["sharpe_ratio"],
            "final_capital": result["final_capital"],
        }
        results.append(record)

        status = "+" if result["total_pnl"] > 0 else "-"
        logger.info("[%d/%d] SL=%.2f TP=%.1f CONF>=%d | %d islem | WR=%%%.1f | PnL=%s%.2f (%%%.1f) | PF=%.2f | DD=%%%.1f | Sharpe=%.2f",
                    i, len(combos), atr_stop, atr_tp, conf_threshold,
                    result["total_trades"], result["win_rate"],
                    status, abs(result["total_pnl"]), result.get("total_pnl_pct", 0),
                    result.get("profit_factor", 0), result["max_drawdown_pct"],
                    result["sharpe_ratio"])

    # Parametreleri geri al
    config.ATR_STOP_MULTIPLIER = original_stop
    config.ATR_TP_MULTIPLIER = original_tp

    # Sonuclari sirala
    if not results:
        logger.info("Hicbir kombinasyon sonuc vermedi!")
        return

    # Karli olanlari filtrele ve sirala
    profitable = [r for r in results if r["total_pnl"] > 0]
    all_sorted = sorted(results, key=lambda x: x["total_pnl"], reverse=True)

    logger.info("\n" + "=" * 80)
    logger.info("OPTIMIZASYON SONUCLARI — %s", symbol)
    logger.info("=" * 80)
    logger.info("Toplam kombinasyon: %d | Karli: %d | Zararda: %d",
                len(results), len(profitable), len(results) - len(profitable))

    logger.info("\n--- EN IYI 5 KOMBINASYON ---")
    for i, r in enumerate(all_sorted[:5], 1):
        logger.info("#%d  SL=%.2f  TP=%.1f  CONF>=%d  |  %d islem  WR=%%%.1f  PnL=%.2f (%%%.1f)  PF=%.2f  DD=%%%.1f  Sharpe=%.2f",
                    i, r["atr_stop"], r["atr_tp"], r["conf_threshold"],
                    r["trades"], r["win_rate"], r["total_pnl"], r["pnl_pct"],
                    r["profit_factor"], r["max_dd"], r["sharpe"])

    logger.info("\n--- EN KOTU 3 KOMBINASYON ---")
    for i, r in enumerate(all_sorted[-3:], 1):
        logger.info("#%d  SL=%.2f  TP=%.1f  CONF>=%d  |  %d islem  WR=%%%.1f  PnL=%.2f (%%%.1f)  PF=%.2f  DD=%%%.1f",
                    i, r["atr_stop"], r["atr_tp"], r["conf_threshold"],
                    r["trades"], r["win_rate"], r["total_pnl"], r["pnl_pct"],
                    r["profit_factor"], r["max_dd"])

    if profitable:
        best = all_sorted[0]
        logger.info("\n" + "=" * 80)
        logger.info("ONERILEN PARAMETRELER:")
        logger.info("  ATR_STOP_MULTIPLIER = %.2f", best["atr_stop"])
        logger.info("  ATR_TP_MULTIPLIER   = %.1f", best["atr_tp"])
        logger.info("  CONFLUENCE_THRESHOLD = %d", best["conf_threshold"])
        logger.info("  Beklenen: %%%.1f win rate, %.2f profit factor, %%%.1f max DD",
                    best["win_rate"], best["profit_factor"], best["max_dd"])
        logger.info("=" * 80)
    else:
        logger.info("\nHicbir kombinasyon karli degil. Strateji mantigi gozden gecirilmeli.")

    return all_sorted


if __name__ == "__main__":
    symbol = sys.argv[1] if len(sys.argv) > 1 else "BTC/USDT"
    run_optimizer(symbol)
