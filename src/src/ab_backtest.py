from dataclasses import dataclass
from typing import Dict, Optional, Literal

from src.data.oracle_prices import OraclePriceFeed
from src.data.features import compute_features

Side = Literal["YES", "NO", "SKIP"]

# CONFIG
TIMEFRAME = "15m"
DAYS = 7
HORIZON_BARS = 1          # 1 vela de 15m = 15 minutos
ENTRY_PRICE = 0.5         # precio asumido por share (sin CLOB todavía)
SIZE = 10.0               # tamaño por trade (shares)
START_BALANCE = 1000.0

@dataclass
class Stats:
    balance: float = START_BALANCE
    equity_peak: float = START_BALANCE
    max_drawdown: float = 0.0
    trades: int = 0
    wins: int = 0
    pnl: float = 0.0

    def apply_pnl(self, pnl: float):
        self.balance += pnl
        self.pnl += pnl
        if self.balance > self.equity_peak:
            self.equity_peak = self.balance
        dd = (self.equity_peak - self.balance) / self.equity_peak if self.equity_peak > 0 else 0
        if dd > self.max_drawdown:
            self.max_drawdown = dd

def outcome_up(close_now: float, close_future: float) -> Optional[bool]:
    # True = UP, False = DOWN, None = flat (empate)
    if close_future > close_now:
        return True
    if close_future < close_now:
        return False
    return None

def payout_for_side(side: Side, up: Optional[bool]) -> Optional[float]:
    if up is None:
        return None
    if side == "YES":
        return 1.0 if up else 0.0
    if side == "NO":
        return 1.0 if (not up) else 0.0
    return None

# ---------- STRATEGIES (señales) ----------

class BaselineDirection:
    """
    Baseline simple y útil (no depende de prob):
    - si momentum_3 > 0 => YES
    - si momentum_3 < 0 => NO
    - si = 0 => SKIP
    """
    def decide(self, row) -> Side:
        m = row["momentum_3"]
        if m > 0:
            return "YES"
        if m < 0:
            return "NO"
        return "SKIP"

class RSIReversionSignal:
    """
    Señal RSI:
    - RSI < 30 => YES (mean reversion up)
    - RSI > 70 => NO  (mean reversion down)
    - else SKIP
    """
    def __init__(self, low=30.0, high=70.0):
        self.low = low
        self.high = high

    def decide(self, row) -> Side:
        rsi = row["rsi_14"]
        if rsi < self.low:
            return "YES"
        if rsi > self.high:
            return "NO"
        return "SKIP"

def main():
    feed = OraclePriceFeed()
    limit = int((DAYS * 24 * 60) / 15) + 50  # margen
    df = feed.get_ohlcv(timeframe=TIMEFRAME, limit=limit)

    df_feat = compute_features(df).dropna().reset_index(drop=True)

    strategies: Dict[str, Dict] = {
        "baseline_direction": {"model": BaselineDirection(), "stats": Stats()},
        "rsi_reversion": {"model": RSIReversionSignal(), "stats": Stats()},
    }

    # recorremos velas, dejando margen para mirar HORIZON_BARS hacia adelante
    last_i = len(df_feat) - 1 - HORIZON_BARS
    for i in range(last_i):
        row = df_feat.iloc[i]
        close_now = float(row["close"])
        close_future = float(df_feat.iloc[i + HORIZON_BARS]["close"])
        up = outcome_up(close_now, close_future)

        # si queda flat, lo saltamos (empate)
        if up is None:
            continue

        for name, ctx in strategies.items():
            side: Side = ctx["model"].decide(row)
            if side == "SKIP":
                continue

            payout = payout_for_side(side, up)
            if payout is None:
                continue

            # PnL por share = payout - entry_price
            trade_pnl = (payout - ENTRY_PRICE) * SIZE

            st: Stats = ctx["stats"]
            st.trades += 1
            if payout == 1.0:
                st.wins += 1
            st.apply_pnl(trade_pnl)

    print("\n=== A/B BACKTEST RESULTS (7 days, oracle outcome) ===")
    for name, ctx in strategies.items():
        st: Stats = ctx["stats"]
        winrate = (st.wins / st.trades * 100.0) if st.trades else 0.0
        print(f"\nStrategy: {name}")
        print(f"  Balance final: {st.balance:.2f}")
        print(f"  Trades: {st.trades}")
        print(f"  Wins: {st.wins}  (winrate {winrate:.2f}%)")
        print(f"  PnL: {st.pnl:.2f}")
        print(f"  Max drawdown: {st.max_drawdown*100.0:.2f}%")

if __name__ == "__main__":
    main()
