"""
Backtest motoru — geçmiş veriyle strateji testi.
"""

import logging
import pandas as pd
import numpy as np
from datetime import datetime
from core.risk_manager import RiskManager
from analysis.confluence import ConfluenceAnalyzer
from analysis.market_regime import MarketRegime
from indicators.trend import add_all_emas, add_macd, add_adx
from indicators.momentum import add_rsi
from indicators.volatility import add_atr
from indicators.volume import add_volume_ma
import config

logger = logging.getLogger(__name__)


class Backtester:
    """Geçmiş veriyle strateji testi."""

    def __init__(self):
        self.risk_manager = RiskManager()
        self.confluence = ConfluenceAnalyzer()
        self.regime_detector = MarketRegime()

    def run(self, df_4h: pd.DataFrame, df_1h: pd.DataFrame,
            df_15m: pd.DataFrame, initial_capital: float = 30.0) -> dict:
        """
        Backtest çalıştır.
        En kısa veri setinin uzunluğu kadar iterasyon yapar.
        """
        capital = initial_capital
        peak_capital = capital
        positions = []
        trades = []
        equity_curve = [capital]

        # En az 100 mum lazım
        min_len = min(len(df_4h), len(df_1h), len(df_15m))
        if min_len < 100:
            return {"error": "Yetersiz veri", "min_bars": min_len}

        lookback_1h = 60   # 1h icin lookback
        lookback_4h = 60   # 4h icin lookback
        lookback_15m = 60  # 15m icin lookback

        # 1h verisi uzerinden iterasyon (ana timeframe)
        # Timestamp-bazli window: gercek veriyle uyumlu
        for i in range(lookback_1h, len(df_1h)):
            current_ts = df_1h.index[i]

            # Timestamp-bazli window'lar (index-bazli degil)
            w_1h = df_1h.iloc[i - lookback_1h:i + 1].copy()
            w_4h = df_4h[df_4h.index <= current_ts].tail(lookback_4h).copy()
            w_15m = df_15m[df_15m.index <= current_ts].tail(lookback_15m).copy()

            if len(w_4h) < 50 or len(w_1h) < 50 or len(w_15m) < 20:
                equity_curve.append(capital)
                continue

            current_price = w_1h["close"].iloc[-1]

            # Açık pozisyon varsa kontrol et
            if positions:
                pos = positions[0]
                capital, closed = self._check_position(
                    pos, current_price, capital
                )
                if closed:
                    trades.append(closed)
                    positions.clear()

                peak_capital = max(peak_capital, capital)
                equity_curve.append(capital)
                continue

            # Sinyal üret
            signal = self.confluence.calculate(w_4h, w_1h, w_15m)
            regime = self.regime_detector.detect(w_1h)

            # Filtreler
            if signal["direction"] == "WAIT":
                equity_curve.append(capital)
                continue
            if regime["regime"] in ("HIGH_VOLATILITY", "LOW_VOLATILITY", "RANGING"):
                if abs(signal["score"]) < 5:
                    equity_curve.append(capital)
                    continue

            # ATR hesapla
            w_atr = add_atr(w_1h.copy())
            atr = w_atr["atr"].iloc[-1]
            if pd.isna(atr) or atr <= 0:
                equity_curve.append(capital)
                continue

            direction = signal["direction"]
            entry = current_price
            sl = self.risk_manager.calculate_stop_loss(entry, direction, atr)
            tp1, tp2, tp3 = self.risk_manager.calculate_take_profit(entry, sl, direction)
            size = self.risk_manager.calculate_position_size(capital, entry, sl)

            if size <= 0:
                equity_curve.append(capital)
                continue

            positions.append({
                "direction": direction,
                "entry": entry,
                "stop_loss": sl,
                "tp1": tp1, "tp2": tp2, "tp3": tp3,
                "size": size,
                "tp1_hit": False, "tp2_hit": False,
                "bar_index": i,
            })

            equity_curve.append(capital)

        # Sonuçları hesapla
        return self._calculate_results(trades, equity_curve, initial_capital)

    def _check_position(self, pos: dict, price: float,
                        capital: float) -> tuple:
        """Pozisyon kontrolü: SL/TP hit mi? Tum partial PnL'ler trade kaydina dahil."""
        direction = pos["direction"]
        entry = pos["entry"]
        sl = pos["stop_loss"]
        size = pos["size"]
        # Birikimli partial PnL takibi
        if "partial_pnl" not in pos:
            pos["partial_pnl"] = 0.0
            pos["original_size"] = size

        # Stop loss
        sl_hit_long = direction == "LONG" and price <= sl
        sl_hit_short = direction == "SHORT" and price >= sl
        if sl_hit_long or sl_hit_short:
            if direction == "LONG":
                pnl = (sl - entry) * size * config.LEVERAGE
            else:
                pnl = (entry - sl) * size * config.LEVERAGE
            total_pnl = pos["partial_pnl"] + pnl
            reason = "STOP_LOSS"
            if pos.get("tp1_hit"):
                reason = "SL_AFTER_TP1"  # Break-even veya trailing
            if pos.get("tp2_hit"):
                reason = "SL_AFTER_TP2"
            return capital + pnl, {
                "entry": entry, "exit": price, "pnl": total_pnl,
                "direction": direction, "reason": reason}

        # TP1: %50 kapat
        if not pos.get("tp1_hit"):
            hit = (direction == "LONG" and price >= pos["tp1"]) or \
                  (direction == "SHORT" and price <= pos["tp1"])
            if hit:
                close_size = size * 0.5
                pnl_partial = abs(pos["tp1"] - entry) * close_size * config.LEVERAGE
                capital += pnl_partial
                pos["partial_pnl"] += pnl_partial
                pos["tp1_hit"] = True
                pos["stop_loss"] = entry  # Break-even
                pos["size"] = size - close_size

        # TP2: kalan %60'ini kapat (orijinalin %30'u)
        if pos.get("tp1_hit") and not pos.get("tp2_hit"):
            hit = (direction == "LONG" and price >= pos["tp2"]) or \
                  (direction == "SHORT" and price <= pos["tp2"])
            if hit:
                close_size = pos["size"] * 0.6
                pnl_partial = abs(pos["tp2"] - entry) * close_size * config.LEVERAGE
                capital += pnl_partial
                pos["partial_pnl"] += pnl_partial
                pos["tp2_hit"] = True
                pos["size"] -= close_size

        # TP3: kalanin tamami
        if pos.get("tp2_hit"):
            hit = (direction == "LONG" and price >= pos["tp3"]) or \
                  (direction == "SHORT" and price <= pos["tp3"])
            if hit:
                pnl_partial = abs(pos["tp3"] - entry) * pos["size"] * config.LEVERAGE
                total_pnl = pos["partial_pnl"] + pnl_partial
                return capital + pnl_partial, {
                    "entry": entry, "exit": pos["tp3"], "pnl": total_pnl,
                    "direction": direction, "reason": "TP3_FULL"}

        return capital, None

    def _calculate_results(self, trades: list, equity_curve: list,
                           initial_capital: float) -> dict:
        """Backtest sonuçlarını hesapla."""
        if not trades:
            return {
                "total_trades": 0,
                "win_rate": 0,
                "total_pnl": 0,
                "max_drawdown": 0,
                "sharpe_ratio": 0,
                "equity_curve": equity_curve,
            }

        wins = [t for t in trades if t["pnl"] > 0]
        losses = [t for t in trades if t["pnl"] <= 0]

        # Max drawdown
        peak = initial_capital
        max_dd = 0
        for eq in equity_curve:
            if eq > peak:
                peak = eq
            dd = (peak - eq) / peak if peak > 0 else 0
            max_dd = max(max_dd, dd)

        # Sharpe ratio (basit)
        returns = []
        for i in range(1, len(equity_curve)):
            if equity_curve[i - 1] > 0:
                returns.append((equity_curve[i] - equity_curve[i - 1]) / equity_curve[i - 1])

        sharpe = 0
        if returns:
            mean_r = np.mean(returns)
            std_r = np.std(returns)
            if std_r > 0:
                sharpe = (mean_r / std_r) * np.sqrt(252 * 24)  # 1h bar icin yillik

        total_pnl = sum(t["pnl"] for t in trades)
        avg_win = np.mean([t["pnl"] for t in wins]) if wins else 0
        avg_loss = np.mean([t["pnl"] for t in losses]) if losses else 0

        return {
            "total_trades": len(trades),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": round(len(wins) / len(trades) * 100, 1) if trades else 0,
            "total_pnl": round(total_pnl, 4),
            "total_pnl_pct": round(total_pnl / initial_capital * 100, 1),
            "avg_win": round(avg_win, 4),
            "avg_loss": round(avg_loss, 4),
            "profit_factor": round(abs(sum(t["pnl"] for t in wins) /
                                       sum(t["pnl"] for t in losses)), 2)
                             if losses and sum(t["pnl"] for t in losses) != 0 else 0,
            "max_drawdown_pct": round(max_dd * 100, 1),
            "sharpe_ratio": round(sharpe, 2),
            "final_capital": round(equity_curve[-1], 2),
            "equity_curve": equity_curve,
            "trades": trades,
        }
