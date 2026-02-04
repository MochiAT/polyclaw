from typing import Literal, Dict

Decision = Literal["YES", "NO", "SKIP"]
ExitDecision = Literal["EXIT", "HOLD"]

class RSIReversionV3:
    """
    RSI Reversion v3:
    - RSI extremo + ATR filtro
    - Exit por RSI neutral / momentum
    - Filtro de tendencia EMA(50/200):
        bullish => solo YES
        bearish => solo NO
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

        regime = int(features.get("trend_regime", 0))
        rsi = float(features["rsi_14"])

        want = "SKIP"
        if rsi < self.rsi_low:
            want = "YES"
        elif rsi > self.rsi_high:
            want = "NO"

        if want == "SKIP":
            return "SKIP"

        # Trend filter:
        # bullish => only YES, bearish => only NO
        if regime == 1 and want != "YES":
            return "SKIP"
        if regime == -1 and want != "NO":
            return "SKIP"

        return want

    def decide_exit(self, features: Dict, trade) -> ExitDecision:
        rsi = float(features["rsi_14"])
        mom = float(features["momentum_3"])

        if trade.side == "YES":
            if rsi > self.rsi_exit_high or mom < 0:
                return "EXIT"

        if trade.side == "NO":
            if rsi < self.rsi_exit_low or mom > 0:
                return "EXIT"

        return "HOLD"
