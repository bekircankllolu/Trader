"""
Momentum indikatörleri: RSI, Stochastic, MFI
"""

import pandas as pd
import ta


def add_rsi(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """RSI hesapla."""
    df["rsi"] = ta.momentum.rsi(df["close"], window=period)
    return df


def add_stochastic(df: pd.DataFrame, period: int = 14,
                   smooth_k: int = 3, smooth_d: int = 3) -> pd.DataFrame:
    """Stochastic Oscillator."""
    stoch = ta.momentum.StochasticOscillator(
        df["high"], df["low"], df["close"],
        window=period, smooth_window=smooth_k
    )
    df["stoch_k"] = stoch.stoch()
    df["stoch_d"] = stoch.stoch_signal()
    return df


def add_mfi(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """Money Flow Index."""
    df["mfi"] = ta.volume.money_flow_index(
        df["high"], df["low"], df["close"], df["volume"], window=period
    )
    return df
