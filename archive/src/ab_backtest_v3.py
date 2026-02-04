from src.data.oracle_prices import OraclePriceFeed
from src.data.features_v2 import compute_features_v2
from src.ab_backtest import outcome_up, payout_for_side, Stats, ENTRY_PRICE, SIZE, TIMEFRAME, DAYS
from src.strategy.rsi_reversion_v3 import RSIReversionV3

def row_to_features(row) -> dict:
    # Convertimos la fila a dict con keys esperadas por la estrategia v3
    return {
        "close": float(row["close"]),
        "rsi_14": float(row["rsi_14"]),
        "momentum_3": float(row["momentum_3"]),
        "atr_14": float(row["atr_14"]),
        "trend_regime": int(row["trend_regime"]),
    }

def main():
    feed = OraclePriceFeed()
    limit = int((DAYS * 24 * 60) / 15) + 250  # margen extra por EMA200
    df = feed.get_ohlcv(timeframe=TIMEFRAME, limit=limit)
    df_feat = compute_features_v2(df).dropna().reset_index(drop=True)

    strat = RSIReversionV3()
    stats = Stats()

    last_i = len(df_feat) - 2
    for i in range(last_i):
        row = df_feat.iloc[i]
        close_now = float(row["close"])
        close_future = float(df_feat.iloc[i + 1]["close"])
        up = outcome_up(close_now, close_future)
        if up is None:
            continue

        features = row_to_features(row)
        side = strat.decide_entry(features)
        if side == "SKIP":
            continue

        payout = payout_for_side(side, up)
        if payout is None:
            continue

        trade_pnl = (payout - ENTRY_PRICE) * SIZE
        stats.trades += 1
        if payout == 1.0:
            stats.wins += 1
        stats.apply_pnl(trade_pnl)

    print("\n=== RSI V3 BACKTEST (7 days) ===")
    winrate = (stats.wins / stats.trades * 100) if stats.trades else 0
    print(f"Balance final: {stats.balance:.2f}")
    print(f"Trades: {stats.trades}")
    print(f"Wins: {stats.wins} ({winrate:.2f}%)")
    print(f"PnL: {stats.pnl:.2f}")
    print(f"Max DD: {stats.max_drawdown*100:.2f}%")

if __name__ == "__main__":
    main()
