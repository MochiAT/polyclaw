from typing import Literal, Dict

Decision = Literal["YES", "NO", "SKIP"]
ExitDecision = Literal["EXIT", "HOLD"]

class RSIReversionStrategy:
    def __init__(
        self,
        rsi_low: float = 30.0,
        rsi_high: float = 70.0,
        rsi_exit_low: float = 45.0,
        rsi_exit_high: float = 55.0,
    ):
        self.rsi_low = rsi_low
        self.rsi_high = rsi_high
        self.rsi_exit_low = rsi_exit_low
        self.rsi_exit_high = rsi_exit_high

    def decide_entry(self, features: Dict) -> Decision:
        rsi = features["rsi_14"]
        if rsi < self.rsi_low:
            return "YES"
        if rsi > self.rsi_high:
            return "NO"
        return "SKIP"

    def decide_exit(self, features: Dict, trade) -> ExitDecision:
        rsi = features["rsi_14"]
        if trade.side == "YES" and rsi > self.rsi_exit_high:
            return "EXIT"
        if trade.side == "NO" and rsi < self.rsi_exit_low:
            return "EXIT"
        return "HOLD"
