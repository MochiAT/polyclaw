from typing import Literal, Dict

Decision = Literal["YES", "NO", "SKIP"]

class RSIReversionV3C:
    """
    Variante para validar señal:
    - thresholds suaves (40/60)
    - sin filtro ATR
    - trend_regime opcional (si quieres, lo puedes usar luego)
    """
    def __init__(self, rsi_low=40.0, rsi_high=60.0):
        self.rsi_low = rsi_low
        self.rsi_high = rsi_high

    def decide_entry(self, features: Dict) -> Decision:
        rsi = float(features["rsi_14"])
        if rsi < self.rsi_low:
            return "YES"
        if rsi > self.rsi_high:
            return "NO"
        return "SKIP"
