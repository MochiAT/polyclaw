from dataclasses import dataclass, field
from typing import List, Dict, Optional

@dataclass
class Trade:
    trade_id: int
    market_id: int
    side: str              # "YES" o "NO"
    size: float
    entry_price: float
    status: str = "OPEN"   # "OPEN" | "CLOSED"
    exit_price: Optional[float] = None
    pnl: float = 0.0

@dataclass
class PaperExecutor:
    starting_balance: float
    balance: float = field(init=False)
    trades: List[Trade] = field(default_factory=list)
    _next_trade_id: int = field(default=1, init=False)

    def __post_init__(self):
        self.balance = float(self.starting_balance)

    def place_trade(self, market_id: int, side: str, price: float, size: float) -> Trade:
        """
        Abre una posición paper. Mantiene compatibilidad con el código actual.
        """
        cost = float(size) * float(price)
        if cost > self.balance:
            raise ValueError("Insufficient balance for paper trade")

        self.balance -= cost

        t = Trade(
            trade_id=self._next_trade_id,
            market_id=int(market_id),
            side=str(side).upper(),
            size=float(size),
            entry_price=float(price),
        )
        self._next_trade_id += 1
        self.trades.append(t)
        return t

    def close_trade(self, trade_id: int, price: float) -> Trade:
        """
        Cierra una posición y calcula PnL.
        Modelo simple:
          - YES: PnL = (exit - entry) * size
          - NO : PnL = ((1-exit) - (1-entry)) * size = (entry - exit) * size
        """
        t = next((x for x in self.trades if x.trade_id == trade_id), None)
        if t is None:
            raise ValueError("Trade not found")
        if t.status != "OPEN":
            raise ValueError("Trade already closed")

        exit_price = float(price)
        t.exit_price = exit_price
        t.status = "CLOSED"

        if t.side == "YES":
            t.pnl = (exit_price - t.entry_price) * t.size
        elif t.side == "NO":
            t.pnl = (t.entry_price - exit_price) * t.size
        else:
            raise ValueError("Invalid side")

        # Devolvemos el principal "mark-to-market" simplificado:
        # Al cerrar, recuperas exit_price*size para YES, o (1-exit_price)*size para NO
        if t.side == "YES":
            self.balance += exit_price * t.size
        else:  # NO
            self.balance += (1.0 - exit_price) * t.size

        return t

    def open_trades(self) -> List[Trade]:
        return [t for t in self.trades if t.status == "OPEN"]

    def summary(self) -> Dict:
        realized = sum(t.pnl for t in self.trades if t.status == "CLOSED")
        return {
            "balance": round(self.balance, 6),
            "num_trades": len(self.trades),
            "open_trades": len(self.open_trades()),
            "realized_pnl": round(realized, 6),
            "trades": [
                {
                    "trade_id": t.trade_id,
                    "market_id": t.market_id,
                    "side": t.side,
                    "size": t.size,
                    "entry_price": t.entry_price,
                    "status": t.status,
                    "exit_price": t.exit_price,
                    "pnl": round(t.pnl, 6),
                }
                for t in self.trades
            ],
        }
