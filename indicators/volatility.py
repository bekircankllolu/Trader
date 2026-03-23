"""
Volatilite indikatörleri: ATR, Bollinger Bands
"""

import pandas as pd
import ta


def add_atr(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """Average True Range."""
    df["atr"] = ta.volatility.average_true_range(
        df["high"], df["low"], df["close"], window=period
    )
    return df


def add_bollinger_bands(df: pd.DataFrame, period: int = 20,
                        std: float = 2.0) -> pd.DataFrame:
    """Bollinger Bands (üst, orta, alt bant)."""
    bb = ta.volatility.BollingerBands(df["close"], window=period,
                                       window_dev=std)
    df["bb_upper"] = bb.bollinger_hband()
    df["bb_middle"] = bb.bollinger_mavg()
    df["bb_lower"] = bb.bollinger_lband()
    df["bb_width"] = bb.bollinger_wband()
    df["bb_pct"] = bb.bollinger_pband()  # %B
    return df
