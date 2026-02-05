import pandas as pd
from src.data.features import compute_features

def compute_features_bb(df: pd.DataFrame, window: int = 20, n_std: float = 2.0) -> pd.DataFrame:
    """
    Añade Bollinger Bands y un par de features útiles:
      - bb_mid, bb_upper, bb_lower
      - bb_percent: posición del precio dentro de las bandas (0..1 aprox)
      - bb_z: z-score relativo a la banda media
    """
    out = compute_features(df).copy()

    mid = out["close"].rolling(window).mean()
    std = out["close"].rolling(window).std(ddof=0)

    out["bb_mid"] = mid
    out["bb_upper"] = mid + n_std * std
    out["bb_lower"] = mid - n_std * std

    width = (out["bb_upper"] - out["bb_lower"]).replace(0, pd.NA)
    out["bb_percent"] = (out["close"] - out["bb_lower"]) / width
    out["bb_z"] = (out["close"] - out["bb_mid"]) / std.replace(0, pd.NA)

    return out
