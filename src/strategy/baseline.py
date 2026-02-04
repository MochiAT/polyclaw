from typing import Literal

Decision = Literal["YES", "NO", "SKIP"]

class BaselineStrategy:
    def __init__(self, threshold: float = 0.5):
        self.threshold = threshold

    def decide(self, prob_yes: float) -> Decision:
        if prob_yes < self.threshold:
            return "YES"
        elif prob_yes > self.threshold:
            return "NO"
        return "SKIP"
