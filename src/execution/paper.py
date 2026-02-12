from dataclasses import dataclass, field
from typing import List, Dict, Optional
import threading

from src.execution_safety import ExecutionSafety, OrderIntent, ExecutionResult, ExecutionStatus
from src.market_risk_sentinel import MarketRiskSentinel, RiskState, RiskOutput, OrderPolicy
from src.portfolio_guardrails import PortfolioGuardrails, PortfolioState
from src.logging_config import get_logger

logger = get_logger("paper_executor")

@dataclass
class Trade:
    trade_id: int
    market_id: int
    side: str  # "YES" o "NO"
    size: float
    entry_price: float
    status: str = "OPEN"  # "OPEN" | "CLOSED"
    exit_price: Optional[float] = None
    pnl: float = 0.0

@dataclass
class PaperExecutor:
    starting_balance: float
    balance: float = field(init=False)
    trades: List[Trade] = field(default_factory=list)
    _next_trade_id: int = field(default=1, init=False)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def __post_init__(self):
        self.balance = float(self.starting_balance)
        # Initialize Execution Safety
        self.execution_safety = ExecutionSafety()
        # Initialize Market Risk Sentinel
        self.market_sentinel = MarketRiskSentinel(asset="BTC")
        # Initialize Portfolio Guardrails
        self.portfolio_guardrails = PortfolioGuardrails()
        logger.info("PaperExecutor initialized with Execution Safety, Market Risk Sentinel, and Portfolio Guardrails")

    def place_trade(self, market_id: int, side: str, price: float, size: float, urgency: str = "normal") -> Trade:
        """
        Abre una posicion paper con Execution Safety integration.
        """
        with self._lock:
            # Validate order with Execution Safety
            order_intent = OrderIntent(
                symbol=str(market_id),
                side="long" if side == "YES" else "short",
                desired_size=size,
                entry_type="entry",
                urgency=urgency
            )

            # Mock market data for validation
            mock_market_data = {
                "best_bid": price * 0.9995,
                "best_ask": price * 1.0005,
            }

            # Evaluate market state with Market Risk Sentinel
            sentinel_market_data = {
                "open": price,
                "close": price,
                "high": price * 1.0005,
                "low": price * 0.9995,
                "volume": 100.0,
                "timestamp": threading.get_ident(),
            }

            sentinel_account_state = {
                "equity_current": self.balance,
                "positions": len([t for t in self.trades if t.status == "OPEN"]),
                "intraday_pnl": sum(t.pnl for t in self.trades if t.status == "CLOSED"),
            }

            risk_output = self.market_sentinel.evaluate(
                market_data=sentinel_market_data,
                account_state=sentinel_account_state,
                btc_state=None
            )

            execution_result = self.execution_safety.validate_order(
                order_intent=order_intent,
                risk_output=risk_output,
                market_data=mock_market_data
            )

            if execution_result.execution_status != ExecutionStatus.ACCEPTED:
                logger.warning(
                    f"Order rejected by Execution Safety - "
                    f"Reason: {execution_result.rejected_reason}"
                )
                raise ValueError(f"Order rejected: {execution_result.rejected_reason}")

            # Portfolio Guardrails check (INTEGRATION)
            # Calculate trade cost
            cost = float(size) * float(price)

            # Check drawdown state
            portfolio_state = self.portfolio_guardrails.check_drawdown(
                self.balance,
                equity_peak=float(self.starting_balance)  # Simplified: use starting balance as peak
            )

            if portfolio_state in [PortfolioState.STOP_TRADING, PortfolioState.FREEZE]:
                logger.warning(
                    f"Order rejected by Portfolio Guardrails - State: {portfolio_state.name}"
                )
                raise ValueError(f"Portfolio limit exceeded: {portfolio_state.name}")

            # Check position size
            if not self.portfolio_guardrails.check_position_size(cost, self.balance):
                logger.warning(
                    f"Order rejected by Portfolio Guardrails - Position size exceeds limit"
                )
                raise ValueError("Portfolio limit exceeded: Position size too large")

            # Check total exposure
            # Calculate current exposure (simplified: sum of open trade costs)
            current_exposure = sum(
                t.entry_price * t.size
                for t in self.trades
                if t.status == "OPEN"
            )
            new_exposure = current_exposure + cost

            if not self.portfolio_guardrails.check_exposure(new_exposure, self.balance):
                logger.warning(
                    f"Order rejected by Portfolio Guardrails - Total exposure exceeds limit"
                )
                raise ValueError("Portfolio limit exceeded: Total exposure too high")

            # Original trade logic
            if cost > self.balance:
                logger.error(f"Insufficient balance: {self.balance} < {cost}")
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

            logger.info(
                f"Trade placed - ID: {t.trade_id}, Side: {t.side}, "
                f"Size: {t.size}, Price: {t.entry_price}, "
                f"Balance: {self.balance:.2f}"
            )

            return t

    def close_trade(self, trade_id: int, price: float, urgency: str = "normal") -> Trade:
        """
        Cierra una posicion y calcula PnL con Execution Safety integration.
        """
        with self._lock:
            t = next((x for x in self.trades if x.trade_id == trade_id), None)
            if t is None:
                logger.error(f"Trade not found: {trade_id}")
                raise ValueError("Trade not found")
            if t.status != "OPEN":
                logger.error(f"Trade already closed: {trade_id}")
                raise ValueError("Trade already closed")

            # Validate close order with Execution Safety
            order_intent = OrderIntent(
                symbol=str(t.market_id),
                side="long" if t.side == "YES" else "short",
                desired_size=t.size,
                entry_type="exit",
                urgency=urgency
            )

            mock_market_data = {
                "best_bid": price * 0.9995,
                "best_ask": price * 1.0005,
            }

            # Evaluate market state with Market Risk Sentinel
            sentinel_market_data = {
                "open": price,
                "close": price,
                "high": price * 1.0005,
                "low": price * 0.9995,
                "volume": 100.0,
                "timestamp": threading.get_ident(),
            }

            sentinel_account_state = {
                "equity_current": self.balance,
                "positions": len([t for t in self.trades if t.status == "OPEN"]),
                "intraday_pnl": sum(t.pnl for t in self.trades if t.status == "CLOSED"),
            }

            risk_output = self.market_sentinel.evaluate(
                market_data=sentinel_market_data,
                account_state=sentinel_account_state,
                btc_state=None
            )

            execution_result = self.execution_safety.validate_order(
                order_intent=order_intent,
                risk_output=risk_output,
                market_data=mock_market_data
            )

            if execution_result.execution_status != ExecutionStatus.ACCEPTED:
                logger.warning(
                    f"Close order rejected by Execution Safety - "
                    f"Reason: {execution_result.rejected_reason}"
                )
                raise ValueError(f"Close order rejected: {execution_result.rejected_reason}")

            # Portfolio Guardrails check (INTEGRATION)
            # Check drawdown state
            portfolio_state = self.portfolio_guardrails.check_drawdown(
                self.balance,
                equity_peak=float(self.starting_balance)
            )

            if portfolio_state == PortfolioState.FREEZE:
                logger.warning(
                    f"Close order rejected by Portfolio Guardrails - State: {portfolio_state.name}"
                )
                raise ValueError(f"Portfolio limit exceeded: {portfolio_state.name} - Cannot close")

            # Original close logic
            exit_price = float(price)
            t.exit_price = exit_price
            t.status = "CLOSED"

            if t.side == "YES":
                t.pnl = (exit_price - t.entry_price) * t.size
            elif t.side == "NO":
                t.pnl = (t.entry_price - exit_price) * t.size
            else:
                raise ValueError("Invalid side")

            # Devolvemos el principal "mark-to-market" simplificado
            if t.side == "YES":
                self.balance += exit_price * t.size
            else:  # NO
                self.balance += (1.0 - exit_price) * t.size

            logger.info(
                f"Trade closed - ID: {t.trade_id}, PnL: {t.pnl:.4f}, "
                f"Exit Price: {exit_price}, Balance: {self.balance:.2f}"
            )

            return t

    def open_trades(self) -> List[Trade]:
        with self._lock:
            return [t for t in self.trades if t.status == "OPEN"]

    def summary(self) -> Dict:
        with self._lock:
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
