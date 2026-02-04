import pandas as pd
from src.data.features import compute_features

def compute_features_v2(df: pd.DataFrame) -> pd.DataFrame:
    out = compute_features(df).copy()

    # Trend filter (EMA)
    out["ema_50"] = out["close"].ewm(span=50, adjust=False).mean()
    out["ema_200"] = out["close"].ewm(span=200, adjust=False).mean()

    # Regime: 1 bullish, -1 bearish
    out["trend_regime"] = (out["ema_50"] > out["ema_200"]).astype(int)
    out.loc[out["ema_50"] < out["ema_200"], "trend_regime"] = -1

    return out
