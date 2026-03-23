"""
Hacim indikatörleri: VWAP, OBV, Volume MA
"""

import pandas as pd
import numpy as np
import ta


def add_obv(df: pd.DataFrame) -> pd.DataFrame:
    """On-Balance Volume."""
    df["obv"] = ta.volume.on_balance_volume(df["close"], df["volume"])
    return df


def add_vwap(df: pd.DataFrame) -> pd.DataFrame:
    """
    Volume Weighted Average Price.
    ta kütüphanesinde VWAP yok, manuel hesaplıyoruz.
    """
    typical_price = (df["high"] + df["low"] + df["close"]) / 3
    cumulative_tp_vol = (typical_price * df["volume"]).cumsum()
    cumulative_vol = df["volume"].cumsum()
    df["vwap"] = cumulative_tp_vol / cumulative_vol
    return df


def add_volume_ma(df: pd.DataFrame, period: int = 20) -> pd.DataFrame:
    """Hacim hareketli ortalaması."""
    df["volume_ma"] = df["volume"].rolling(window=period).mean()
    df["volume_ratio"] = df["volume"] / df["volume_ma"]
    return df


def add_cvd(df: pd.DataFrame) -> pd.DataFrame:
    """
    Cumulative Volume Delta (yaklaşık).
    Mum kapanışı açılışın üstündeyse alış hacmi, altındaysa satış.
    """
    delta = np.where(
        df["close"] >= df["open"],
        df["volume"],
        -df["volume"]
    )
    df["cvd"] = pd.Series(delta, index=df.index).cumsum()
    return df
