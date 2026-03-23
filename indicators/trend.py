"""
Trend indikatörleri: EMA, MACD, ADX
"""

import pandas as pd
import ta


def add_ema(df: pd.DataFrame, period: int, col_name: str = None) -> pd.DataFrame:
    """EMA hesapla ve DataFrame'e ekle."""
    name = col_name or f"ema_{period}"
    df[name] = ta.trend.ema_indicator(df["close"], window=period)
    return df


def add_all_emas(df: pd.DataFrame, fast: int = 9, slow: int = 21,
                 trend: int = 50) -> pd.DataFrame:
    """3 EMA birden ekle."""
    add_ema(df, fast, "ema_fast")
    add_ema(df, slow, "ema_slow")
    add_ema(df, trend, "ema_trend")
    return df


def add_macd(df: pd.DataFrame, fast: int = 12, slow: int = 26,
             signal: int = 9) -> pd.DataFrame:
    """MACD, sinyal hattı ve histogram ekle."""
    macd_ind = ta.trend.MACD(df["close"], window_slow=slow,
                              window_fast=fast, window_sign=signal)
    df["macd"] = macd_ind.macd()
    df["macd_signal"] = macd_ind.macd_signal()
    df["macd_hist"] = macd_ind.macd_diff()
    return df


def add_adx(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """ADX (Average Directional Index) ekle."""
    adx_ind = ta.trend.ADXIndicator(df["high"], df["low"], df["close"],
                                     window=period)
    df["adx"] = adx_ind.adx()
    df["adx_pos"] = adx_ind.adx_pos()  # +DI
    df["adx_neg"] = adx_ind.adx_neg()  # -DI
    return df
