import pandas as pd
import ta

def compute_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Espera OHLCV con columnas:
    ['timestamp','open','high','low','close','volume']
    Devuelve el mismo DF con features añadidas.
    """
    out = df.copy()

    # RSI
    out["rsi_14"] = ta.momentum.RSIIndicator(
        close=out["close"], window=14
    ).rsi()

    # MACD
    macd = ta.trend.MACD(close=out["close"])
    out["macd"] = macd.macd()
    out["macd_signal"] = macd.macd_signal()
    out["macd_diff"] = macd.macd_diff()

    # Momentum simple
    out["momentum_3"] = out["close"].pct_change(3)
    out["momentum_6"] = out["close"].pct_change(6)

    # Volatilidad (ATR)
    out["atr_14"] = ta.volatility.AverageTrueRange(
        high=out["high"],
        low=out["low"],
        close=out["close"],
        window=14
    ).average_true_range()

    return out


def latest_features(df: pd.DataFrame) -> dict:
    """
    Devuelve solo las features más recientes (última vela cerrada).
    """
    row = df.iloc[-1]
    return {
        "close": float(row["close"]),
        "rsi_14": float(row["rsi_14"]),
        "macd": float(row["macd"]),
        "macd_signal": float(row["macd_signal"]),
        "macd_diff": float(row["macd_diff"]),
        "momentum_3": float(row["momentum_3"]),
        "momentum_6": float(row["momentum_6"]),
        "atr_14": float(row["atr_14"]),
    }
