"""
Parametre optimizasyonu — grid search ile en iyi parametreleri bul.
"""

import logging
import itertools
from copy import deepcopy
from backtest.backtester import Backtester
import config

logger = logging.getLogger(__name__)


class Optimizer:
    """Grid search bazlı parametre optimizasyonu."""

    def __init__(self):
        self.backtester = Backtester()

    def optimize(self, df_4h, df_1h, df_15m,
                 param_grid: dict = None,
                 initial_capital: float = 30.0) -> dict:
        """
        Parametre grid search.

        param_grid örnek:
        {
            "ATR_STOP_MULTIPLIER": [1.0, 1.5, 2.0],
            "ATR_TP_MULTIPLIER": [2.0, 3.0, 4.0],
            "RISK_PER_TRADE": [0.01, 0.015, 0.02],
        }
        """
        if param_grid is None:
            param_grid = {
                "ATR_STOP_MULTIPLIER": [1.0, 1.5, 2.0],
                "ATR_TP_MULTIPLIER": [2.0, 3.0, 4.0],
                "RISK_PER_TRADE": [0.01, 0.015, 0.02],
            }

        # Tüm kombinasyonları üret
        keys = list(param_grid.keys())
        values = list(param_grid.values())
        combinations = list(itertools.product(*values))

        results = []
        total = len(combinations)
        logger.info("Optimizasyon başladı: %d kombinasyon", total)

        # Orijinal config'i sakla
        originals = {k: getattr(config, k) for k in keys}

        for idx, combo in enumerate(combinations):
            # Parametreleri ayarla
            params = dict(zip(keys, combo))
            for k, v in params.items():
                setattr(config, k, v)

            # Backtest çalıştır
            result = self.backtester.run(
                df_4h.copy(), df_1h.copy(), df_15m.copy(), initial_capital
            )

            if "error" in result:
                continue

            results.append({
                "params": params,
                "total_trades": result["total_trades"],
                "win_rate": result.get("win_rate", 0),
                "total_pnl": result.get("total_pnl", 0),
                "max_drawdown": result.get("max_drawdown_pct", 0),
                "sharpe": result.get("sharpe_ratio", 0),
                "profit_factor": result.get("profit_factor", 0),
            })

            if (idx + 1) % 5 == 0:
                logger.info("İlerleme: %d/%d", idx + 1, total)

        # Orijinal config'i geri yükle
        for k, v in originals.items():
            setattr(config, k, v)

        if not results:
            return {"error": "Hiçbir kombinasyon sonuç vermedi"}

        # En iyi sonucu bul (Sharpe ratio + PnL bazlı)
        results.sort(key=lambda x: (x["sharpe"], x["total_pnl"]), reverse=True)

        logger.info("Optimizasyon tamamlandı. En iyi: %s", results[0])

        return {
            "best": results[0],
            "top_5": results[:5],
            "total_tested": len(results),
        }
