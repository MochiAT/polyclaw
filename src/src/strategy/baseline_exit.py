from typing import Literal

Decision = Literal["YES", "NO", "SKIP"]
ExitDecision = Literal["EXIT", "HOLD"]

class BaselineExitStrategy:
    def __init__(self, threshold: float = 0.5, stop_loss: float = 0.08):
        self.threshold = threshold
        self.stop_loss = stop_loss

    def decide_entry(self, prob_yes: float) -> Decision:
        if prob_yes < self.threshold:
            return "YES"
        elif prob_yes > self.threshold:
            return "NO"
        return "SKIP"

    def decide_exit(self, prob_yes: float, entry_price: float, side: str) -> ExitDecision:
        """
        Exit si el precio se mueve en contra más de stop_loss.
        """
        if side == "YES":
            if prob_yes < entry_price * (1 - self.stop_loss):
                return "EXIT"
        else:  # NO
            if prob_yes > entry_price * (1 + self.stop_loss):
                return "EXIT"
        return "HOLD"
