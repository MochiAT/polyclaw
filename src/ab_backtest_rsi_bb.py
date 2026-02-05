from src.data.oracle_prices import OraclePriceFeed
from src.data.features_bb import compute_features_bb
from src.ab_backtest import outcome_up, payout_for_side, Stats, ENTRY_PRICE, SIZE

TIMEFRAME = "15m"
DAYS = 7

def main():
    feed = OraclePriceFeed()
    limit = int((DAYS * 24 * 60) / 15) + 120
    df = feed.get_ohlcv(timeframe=TIMEFRAME, limit=limit)

    df_feat = compute_features_bb(df).dropna().reset_index(drop=True)

    stats = Stats()

    # RSI 40/60 + BB filter
    RSI_LOW, RSI_HIGH = 40.0, 60.0
    BB_LOW, BB_HIGH = 0.2, 0.8

    last_i = len(df_feat) - 2
    for i in range(last_i):
        row = df_feat.iloc[i]
        close_now = float(row["close"])
        close_future = float(df_feat.iloc[i + 1]["close"])
        up = outcome_up(close_now, close_future)
        if up is None:
            continue

        rsi = float(row["rsi_14"])
        bbp = float(row["bb_percent"])

        side = "SKIP"
        if rsi < RSI_LOW and bbp < BB_LOW:
            side = "YES"
        elif rsi > RSI_HIGH and bbp > BB_HIGH:
            side = "NO"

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

    print("\n=== RSI(40/60) + Bollinger filter BACKTEST — 7 days ===")
    winrate = (stats.wins / stats.trades * 100) if stats.trades else 0
    print(f"Balance final: {stats.balance:.2f}")
    print(f"Trades: {stats.trades}")
    print(f"Wins: {stats.wins} ({winrate:.2f}%)")
    print(f"PnL: {stats.pnl:.2f}")
    print(f"Max DD: {stats.max_drawdown*100:.2f}%")

if __name__ == "__main__":
    main()
