from typing import Literal, Dict

Decision = Literal["YES", "NO", "SKIP"]
ExitDecision = Literal["EXIT", "HOLD"]

class RSIReversionV2:
    """
    RSI Reversion v2:
    - Entrada solo en RSI extremo
    - Filtro ATR (evita chop)
    - Exit cuando RSI vuelve a neutral o momentum se gira
    """
    def __init__(
        self,
        rsi_low: float = 30.0,
        rsi_high: float = 70.0,
        rsi_exit_low: float = 45.0,
        rsi_exit_high: float = 55.0,
        min_atr: float = 300.0,
    ):
        self.rsi_low = rsi_low
        self.rsi_high = rsi_high
        self.rsi_exit_low = rsi_exit_low
        self.rsi_exit_high = rsi_exit_high
        self.min_atr = min_atr

    def decide_entry(self, features: Dict) -> Decision:
        if features["atr_14"] < self.min_atr:
            return "SKIP"

        rsi = features["rsi_14"]
        if rsi < self.rsi_low:
            return "YES"
        if rsi > self.rsi_high:
            return "NO"
        return "SKIP"

    def decide_exit(self, features: Dict, trade) -> ExitDecision:
        rsi = features["rsi_14"]
        mom = features["momentum_3"]

        if trade.side == "YES":
            if rsi > self.rsi_exit_high or mom < 0:
                return "EXIT"

        if trade.side == "NO":
            if rsi < self.rsi_exit_low or mom > 0:
                return "EXIT"

        return "HOLD"
