from src.data.oracle_prices import OraclePriceFeed
from src.data.features import compute_features, latest_features
from src.data.rolling_selector import select_current
from src.execution.paper import PaperExecutor
from src.strategy.rsi_reversion import RSIReversionStrategy

def main():
    sel = select_current()
    if not sel:
        print("No active market.")
        return

    print("Market:", sel["slug"])

    feed = OraclePriceFeed()
    df = feed.get_ohlcv(limit=200)
    df_feat = compute_features(df)
    features = latest_features(df_feat)

    print("features:", features)

    strat = RSIReversionStrategy()
    decision = strat.decide_entry(features)
    print("entry decision:", decision)

    pe = PaperExecutor(starting_balance=1000)

    if decision == "SKIP":
        print("No entry.")
        return

    trade = pe.place_trade(
        market_id=sel["market_id"],
        side=decision,
        price=features["close"] / features["close"],  # prob mock ≈ 1 candle
        size=10,
    )

    print("trade opened:", trade.trade_id)

    # Simulamos 5 nuevas velas (como si avanzara el tiempo)
    for i in range(5):
        df = feed.get_ohlcv(limit=200)
        df_feat = compute_features(df)
        features = latest_features(df_feat)

        exit_decision = strat.decide_exit(features, trade)
        print(f"tick {i} rsi={features['rsi_14']:.2f} exit={exit_decision}")

        if exit_decision == "EXIT":
            pe.close_trade(trade.trade_id, price=trade.entry_price)
            break

    print("summary:", pe.summary())

if __name__ == "__main__":
    main()
