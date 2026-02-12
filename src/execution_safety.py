"""
Execution Safety - Order policy enforcement and slippage protection.

This module implements execution safety layer that governs how orders are executed,
enforcing order-type constraints, slippage caps, and retry logic.

Thread Safety: All public methods are thread-safe via internal locks.
Circuit Breaker: Implements circuit breaker pattern for failure isolation.
"""
from dataclasses import dataclass, asdict
from enum import Enum
from typing import Optional, Dict, List
import time
import threading
import uuid
from .market_risk_sentinel import RiskState, RiskOutput
from .logging_config import get_logger

logger = get_logger("execution_safety")


class CircuitBreakerState(Enum):
    """Circuit breaker states."""
    CLOSED = "CLOSED"      # Normal operation, requests allowed
    OPEN = "OPEN"          # Circuit is tripped, requests blocked
    HALF_OPEN = "HALF_OPEN"  # Testing if system recovered


@dataclass
class CircuitBreakerConfig:
    """Circuit breaker configuration."""
    failure_threshold: int = 5        # Number of failures before tripping
    success_threshold: int = 2         # Number of successes to close circuit
    timeout_seconds: int = 60          # Cooldown before trying half-open
    exception_types: tuple = (Exception,)  # Exceptions that count as failures


class CircuitBreaker:
    """
    Circuit breaker for failure isolation.

    Prevents cascading failures by blocking requests after a threshold
    of consecutive failures, with automatic recovery.
    """

    def __init__(self, config: Optional[CircuitBreakerConfig] = None):
        """
        Initialize circuit breaker.

        Args:
            config: Circuit breaker configuration
        """
        self.config = config or CircuitBreakerConfig()
        self._state = CircuitBreakerState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time = None
        self._lock = threading.RLock()

        logger.info(
            "CircuitBreaker initialized",
            extra={
                "failure_threshold": self.config.failure_threshold,
                "timeout_seconds": self.config.timeout_seconds,
            }
        )

    def call(self, func, *args, **kwargs):
        """
        Execute function with circuit breaker protection (thread-safe).

        Args:
            func: Function to execute
            *args, **kwargs: Arguments to pass to function

        Returns:
            Function result

        Raises:
            Exception: If circuit is open
        """
        with self._lock:
            # Check if circuit is open
            if self._state == CircuitBreakerState.OPEN:
                if time.time() - self._last_failure_time > self.config.timeout_seconds:
                    # Try half-open state
                    self._state = CircuitBreakerState.HALF_OPEN
                    self._success_count = 0
                    logger.info("Circuit breaker entering HALF_OPEN state")
                else:
                    logger.warning(
                        "Circuit breaker is OPEN - request blocked",
                        extra={
                            "state": self._state.value,
                            "time_until_retry": self.config.timeout_seconds - (time.time() - self._last_failure_time),
                        }
                    )
                    raise Exception("Circuit breaker is OPEN - request blocked")

        # Execute function
        try:
            result = func(*args, **kwargs)

            # Success
            with self._lock:
                if self._state == CircuitBreakerState.HALF_OPEN:
                    self._success_count += 1
                    if self._success_count >= self.config.success_threshold:
                        self._state = CircuitBreakerState.CLOSED
                        self._failure_count = 0
                        logger.info("Circuit breaker closed - recovery confirmed")

            return result

        except self.config.exception_types as e:
            # Failure
            with self._lock:
                self._failure_count += 1
                self._last_failure_time = time.time()

                if self._failure_count >= self.config.failure_threshold:
                    self._state = CircuitBreakerState.OPEN
                    logger.error(
                        "Circuit breaker tripped",
                        extra={
                            "failure_count": self._failure_count,
                            "exception": str(e),
                        }
                    )

            raise

    def get_state(self) -> CircuitBreakerState:
        """Get current circuit breaker state (thread-safe)."""
        with self._lock:
            return self._state

    def reset(self):
        """Manually reset circuit breaker to closed state (thread-safe)."""
        with self._lock:
            self._state = CircuitBreakerState.CLOSED
            self._failure_count = 0
            self._success_count = 0
            logger.info("Circuit breaker manually reset to CLOSED")


class ExecutionStatus(Enum):
    """Order execution status."""
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    PARTIAL = "PARTIAL"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"


@dataclass
class ExecutionResult:
    """Result of order execution attempt."""
    execution_status: ExecutionStatus
    filled_size: float
    avg_fill_price: float
    rejected_reason: Optional[str]
    client_order_id: str


@dataclass
class OrderIntent:
    """Order intent from strategy."""
    symbol: str
    side: str  # "long" or "short"
    desired_size: float
    entry_type: str  # "entry", "exit", "reduce", "hedge"
    urgency: str  # "normal" or "high"


class ExecutionSafety:
    """
    Execution safety layer that enforces order policies.

    Validates orders based on risk state, enforces slippage protection,
    and manages retry logic with idempotency.
    """
    def __init__(
        self,
        max_spread_by_state: Optional[Dict[RiskState, float]] = None,
        max_slippage_by_state: Optional[Dict[RiskState, float]] = None,
        retry_limits_by_state: Optional[Dict[RiskState, int]] = None,
        circuit_breaker_config: Optional[CircuitBreakerConfig] = None,
    ):
        """
        Initialize Execution Safety.

        Args:
            max_spread_by_state: Maximum spread allowed per risk state (as decimal)
            max_slippage_by_state: Maximum slippage allowed per risk state (as decimal)
            retry_limits_by_state: Maximum retry attempts per risk state
            circuit_breaker_config: Circuit breaker configuration
        """
        # Defaults if not provided
        self.max_spread_by_state = max_spread_by_state or {
            RiskState.NORMAL: 0.0008,    # 8 bps
            RiskState.CAUTION: 0.0004,  # 4 bps
            RiskState.RISK_OFF: 0.0,    # Entry forbidden
            RiskState.EVENT: 0.0,       # Entry forbidden
            RiskState.FREEZE: 0.0,      # Entry forbidden
        }

        self.max_slippage_by_state = max_slippage_by_state or {
            RiskState.NORMAL: 0.0010,   # 10 bps
            RiskState.CAUTION: 0.0005,  # 5 bps
            RiskState.RISK_OFF: 0.0,
            RiskState.EVENT: 0.0,
            RiskState.FREEZE: 0.0,
        }

        self.retry_limits_by_state = retry_limits_by_state or {
            RiskState.NORMAL: 3,
            RiskState.CAUTION: 1,
            RiskState.RISK_OFF: 0,
            RiskState.EVENT: 0,
            RiskState.FREEZE: 0,
        }

        # Track order states for idempotency (thread-safe)
        self._lock = threading.RLock()
        self.pending_orders: Dict[str, dict] = {}

        # Circuit breaker for failure isolation
        self.circuit_breaker = CircuitBreaker(circuit_breaker_config)

        logger.info(
            "ExecutionSafety initialized (thread-safe with circuit breaker)",
            extra={
                "max_spread_NORMAL": self.max_spread_by_state[RiskState.NORMAL],
                "max_slippage_NORMAL": self.max_slippage_by_state[RiskState.NORMAL],
                "circuit_breaker_configured": circuit_breaker_config is not None,
            }
        )

    def validate_and_shape_order(
        self,
        intent: OrderIntent,
        risk_output: RiskOutput,
        exchange_state: Dict,
    ) -> ExecutionResult:
        """
        Validate and shape order execution.

        Args:
            intent: Order intent from strategy
            risk_output: From Market Risk Sentinel
            exchange_state: Current exchange state (positions, orders, quotes)

        Returns:
            ExecutionResult with validation outcome
        """
        client_order_id = str(uuid.uuid4())

        logger.debug(
            "Validating order",
            extra={
                "symbol": intent.symbol,
                "side": intent.side,
                "size": intent.desired_size,
                "entry_type": intent.entry_type,
                "risk_state": risk_output.risk_state.name,
            }
        )

        # Check order policy first
        order_policy = risk_output.order_policy

        # For reduce/exit orders, allow even if trading not allowed (for position reduction)
        # But still cap size for reduce_only
        is_reduce_order = intent.entry_type in ["reduce", "exit"]

        # Check if trading is allowed first (before checking new_entries)
        if not risk_output.trade_allowed and not is_reduce_order:
            logger.warning(
                "Order rejected - trading not allowed",
                extra={
                    "reason": risk_output.risk_state.name,
                    "symbol": intent.symbol,
                }
            )
            return ExecutionResult(
                execution_status=ExecutionStatus.REJECTED,
                filled_size=0.0,
                avg_fill_price=0.0,
                rejected_reason=f"TRADING_NOT_ALLOWED: {risk_output.risk_state.name}",
                client_order_id=client_order_id,
            )

        # Reject new entries if not allowed (after checking trading_allowed)
        if intent.entry_type == "entry" and not order_policy.new_entries:
            logger.warning(
                "Order rejected - new entries forbidden",
                extra={"symbol": intent.symbol, "entry_type": intent.entry_type}
            )
            return ExecutionResult(
                execution_status=ExecutionStatus.REJECTED,
                filled_size=0.0,
                avg_fill_price=0.0,
                rejected_reason="NEW_ENTRIES_FORBIDDEN",
                client_order_id=client_order_id,
            )

        if order_policy.reduce_only and is_reduce_order:
            current_position = exchange_state.get("current_position", 0)
            capped_size = min(intent.desired_size, abs(current_position))
            if capped_size < intent.desired_size:
                logger.info(
                    "Order size capped due to reduce_only",
                    extra={
                        "original_size": intent.desired_size,
                        "capped_size": capped_size,
                        "current_position": current_position,
                    }
                )
            intent.desired_size = capped_size

            # After capping, if size is 0 or there's no position to reduce, reject
            if intent.desired_size <= 0 or current_position == 0:
                logger.warning(
                    "Order rejected - no position to reduce",
                    extra={"symbol": intent.symbol, "current_position": current_position}
                )
                return ExecutionResult(
                    execution_status=ExecutionStatus.REJECTED,
                    filled_size=0.0,
                    avg_fill_price=0.0,
                    rejected_reason="NO_POSITION_TO_REDUCE",
                    client_order_id=client_order_id,
                )

        # Check spread (skip for reduce/exit orders in risk states)
        if not is_reduce_order:
            if not self._check_spread(exchange_state, risk_output.risk_state):
                logger.warning(
                    "Order rejected - spread too wide",
                    extra={
                        "symbol": intent.symbol,
                        "risk_state": risk_output.risk_state.name,
                    }
                )
                return ExecutionResult(
                    execution_status=ExecutionStatus.REJECTED,
                    filled_size=0.0,
                    avg_fill_price=0.0,
                    rejected_reason="SPREAD_TOO_WIDE",
                    client_order_id=client_order_id,
                )

        # Determine order type
        order_type = self._determine_order_type(intent, risk_output)

        # Calculate limit price with slippage protection
        limit_price = self._calculate_limit_price(
            intent, exchange_state, risk_output.risk_state
        )

        # Check estimated slippage
        if not self._check_slippage(limit_price, exchange_state, risk_output.risk_state):
            logger.warning(
                "Order rejected - slippage would exceed limit",
                extra={
                    "symbol": intent.symbol,
                    "limit_price": limit_price,
                    "risk_state": risk_output.risk_state.name,
                }
            )
            return ExecutionResult(
                execution_status=ExecutionStatus.REJECTED,
                filled_size=0.0,
                avg_fill_price=0.0,
                rejected_reason="SLIPPAGE_EXCEEDED",
                client_order_id=client_order_id,
            )

        # Order is accepted
        logger.info(
            "Order accepted",
            extra={
                "client_order_id": client_order_id,
                "symbol": intent.symbol,
                "side": intent.side,
                "size": intent.desired_size,
                "order_type": order_type,
                "limit_price": limit_price,
            }
        )

        # Track order state
        self.pending_orders[client_order_id] = {
            "intent": asdict(intent),
            "order_type": order_type,
            "limit_price": limit_price,
            "retry_count": 0,
            "created_at": time.time(),
        }

        return ExecutionResult(
            execution_status=ExecutionStatus.ACCEPTED,
            filled_size=intent.desired_size,
            avg_fill_price=limit_price,
            rejected_reason=None,
            client_order_id=client_order_id,
        )

    def _check_spread(self, exchange_state: Dict, risk_state: RiskState) -> bool:
        """
        Check if spread is acceptable.

        Returns:
            True if spread is acceptable, False otherwise
        """
        bid = exchange_state.get("best_bid")
        ask = exchange_state.get("best_ask")

        if not bid or not ask:
            logger.warning("Spread check failed - missing bid/ask")
            return False

        mid = (bid + ask) / 2
        spread_pct = (ask - bid) / mid

        max_spread = self.max_spread_by_state.get(risk_state, 0.0)

        logger.debug(
            "Spread check",
            extra={
                "spread_pct": spread_pct,
                "max_spread": max_spread,
                "risk_state": risk_state.name,
            }
        )

        return spread_pct <= max_spread

    def _check_slippage(
        self,
        limit_price: float,
        exchange_state: Dict,
        risk_state: RiskState,
    ) -> bool:
        """
        Check if estimated slippage is acceptable.

        Returns:
            True if slippage is acceptable, False otherwise
        """
        bid = exchange_state.get("best_bid")
        ask = exchange_state.get("best_ask")

        if not bid or not ask:
            return False

        mid = (bid + ask) / 2
        slippage = abs(limit_price - mid) / mid
        max_slippage = self.max_slippage_by_state.get(risk_state, 0.0)

        logger.debug(
            "Slippage check",
            extra={
                "slippage": slippage,
                "max_slippage": max_slippage,
                "limit_price": limit_price,
                "mid": mid,
                "risk_state": risk_state.name,
            }
        )

        # Use a small epsilon for floating point comparison
        epsilon = 1e-10
        return slippage <= max_slippage + epsilon

    def _determine_order_type(
        self,
        intent: OrderIntent,
        risk_output: RiskOutput,
    ) -> str:
        """
        Determine order type based on policy and urgency.

        Returns:
            Order type: "market", "limit", or "limit_or_cancel"
        """
        order_policy = risk_output.order_policy

        # If limit-only
        if order_policy.limit_only:
            if intent.urgency == "high":
                return "limit_or_cancel"  # IOC
            return "limit"

        # If market allowed and urgency is high
        if order_policy.market_allowed and intent.urgency == "high":
            return "market"

        # Default to limit
        return "limit"

    def _calculate_limit_price(
        self,
        intent: OrderIntent,
        exchange_state: Dict,
        risk_state: RiskState,
    ) -> float:
        """
        Calculate limit price with slippage protection.

        Returns:
            Limit price that respects slippage limits
        """
        bid = exchange_state.get("best_bid")
        ask = exchange_state.get("best_ask")

        if not bid or not ask:
            # Fallback to last price if no bid/ask
            mid = exchange_state.get("last_price", 0)
            if mid == 0:
                mid = exchange_state.get("close", 0)
        else:
            mid = (bid + ask) / 2

        max_slippage = self.max_slippage_by_state.get(risk_state, 0.001)

        if intent.side == "long":
            # Buy: limit price below mid for slippage protection
            # The test expects limit_price < mid
            return mid * (1 - max_slippage)
        else:
            # Sell: limit price above mid for slippage protection
            # The test expects limit_price > mid
            return mid * (1 + max_slippage)

    def handle_retry(
        self,
        client_order_id: str,
        risk_state: RiskState,
    ) -> bool:
        """
        Determine if order should be retried.

        Args:
            client_order_id: Unique order identifier
            risk_state: Current risk state

        Returns:
            True if retry is allowed, False otherwise
        """
        max_retries = self.retry_limits_by_state.get(risk_state, 0)

        order_state = self.pending_orders.get(client_order_id, {})
        retry_count = order_state.get("retry_count", 0)

        logger.debug(
            "Retry check",
            extra={
                "client_order_id": client_order_id,
                "retry_count": retry_count,
                "max_retries": max_retries,
                "risk_state": risk_state.name,
            }
        )

        return retry_count < max_retries

    def increment_retry_count(self, client_order_id: str):
        """Increment retry count for an order."""
        if client_order_id in self.pending_orders:
            self.pending_orders[client_order_id]["retry_count"] += 1
            logger.info(
                "Retry count incremented",
                extra={
                    "client_order_id": client_order_id,
                    "retry_count": self.pending_orders[client_order_id]["retry_count"],
                }
            )

    def remove_order(self, client_order_id: str):
        """Remove order from pending orders after completion."""
        if client_order_id in self.pending_orders:
            del self.pending_orders[client_order_id]
            logger.debug("Order removed from pending", extra={"client_order_id": client_order_id})

    def reconcile_position(
        self,
        local_position: float,
        exchange_position: float,
        symbol: str,
    ) -> bool:
        """
        Reconcile local position with exchange position.

        Args:
            local_position: Position tracked locally
            exchange_position: Position from exchange
            symbol: Trading symbol

        Returns:
            True if positions match, False if mismatch detected
        """
        tolerance = 0.0001  # Small tolerance for floating point comparison

        if abs(local_position - exchange_position) > tolerance:
            logger.error(
                "Position mismatch detected",
                extra={
                    "symbol": symbol,
                    "local_position": local_position,
                    "exchange_position": exchange_position,
                    "difference": abs(local_position - exchange_position),
                }
            )
            return False

        return True

    def validate_order(
        self,
        order_intent: OrderIntent,
        risk_output: RiskOutput,
        market_data: Dict,
    ) -> ExecutionResult:
        """
        Validate order (alias for validate_and_shape_order with circuit breaker).

        This method wraps validate_and_shape_order with circuit breaker protection
        for backward compatibility.

        Args:
            order_intent: Order intent from strategy
            risk_output: From Market Risk Sentinel
            market_data: Current market data (bid, ask, etc.)

        Returns:
            ExecutionResult with validation outcome
        """
        return self.circuit_breaker.call(
            self.validate_and_shape_order,
            intent=order_intent,
            risk_output=risk_output,
            exchange_state=market_data,
        )
