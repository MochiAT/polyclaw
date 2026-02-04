import pandas as pd
from src.data.features import compute_features

def compute_features_v3(df: pd.DataFrame) -> pd.DataFrame:
    out = compute_features(df).copy()

    # EMA 20 / 50 (mejor para 15m)
    out["ema_20"] = out["close"].ewm(span=20, adjust=False).mean()
    out["ema_50"] = out["close"].ewm(span=50, adjust=False).mean()

    # Trend regime: 1 bullish, -1 bearish
    out["trend_regime"] = (out["ema_20"] > out["ema_50"]).astype(int)
    out.loc[out["ema_20"] < out["ema_50"], "trend_regime"] = -1

    return out
