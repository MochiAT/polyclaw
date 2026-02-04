from src.data.rolling_selector import select_current
from src.execution.paper import PaperExecutor
from src.strategy.baseline_exit import BaselineExitStrategy
from src.data.mock_prices import get_prob_yes
from src.data.mock_ticks import generate_ticks

def main():
    sel = select_current()
    if not sel:
        print("No active market.")
        return

    print("Market:", sel["slug"])

    entry_prob = get_prob_yes()
    print("entry prob:", entry_prob)

    strat = BaselineExitStrategy(threshold=0.5, stop_loss=0.08)
    decision = strat.decide_entry(entry_prob)
    print("entry decision:", decision)

    pe = PaperExecutor(starting_balance=1000)

    if decision == "SKIP":
        print("No entry.")
        return

    trade = pe.place_trade(
        market_id=sel["market_id"],
        side=decision,
        price=entry_prob if decision == "YES" else 1 - entry_prob,
        size=10,
    )

    print("trade opened:", trade.trade_id)

    for i, p in enumerate(generate_ticks(entry_prob, steps=20)):
        print(f"tick {i}: prob={p}")
        exit_decision = strat.decide_exit(
            prob_yes=p,
            entry_price=trade.entry_price,
            side=trade.side,
        )
        if exit_decision == "EXIT":
            pe.close_trade(trade.trade_id, price=p)
            print("EXIT at:", p)
            break

    print("summary:", pe.summary())

if __name__ == "__main__":
    main()
