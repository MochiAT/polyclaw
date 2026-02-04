from src.data.rolling_selector import select_current
from src.strategy.baseline import BaselineStrategy
from src.execution.paper import PaperExecutor
from src.data.mock_prices import get_prob_yes

def main():
    sel = select_current()
    if not sel:
        print("No active market.")
        return

    print("Trading market:", sel["slug"])

    prob_yes = get_prob_yes()
    print("prob_yes:", prob_yes)

    strat = BaselineStrategy(threshold=0.5)
    decision = strat.decide(prob_yes)
    print("decision:", decision)

    pe = PaperExecutor(starting_balance=1000)

    if decision != "SKIP":
        pe.place_trade(
            market_id=sel["market_id"],
            side=decision,
            price=prob_yes if decision == "YES" else 1 - prob_yes,
            size=10,
        )

    print("summary:", pe.summary())

if __name__ == "__main__":
    main()
