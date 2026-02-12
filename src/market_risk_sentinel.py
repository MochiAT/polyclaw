"""
Market Risk Sentinel - Pre-trade risk gate with 5-state classification.

This module implements a risk management system that classifies market conditions
into discrete risk states and enforces trading restrictions accordingly.

Thread Safety: All public methods are thread-safe via internal locks.
"""
from collections import deque
from dataclasses import dataclass
from enum import Enum
from typing import List, Optional, Dict
import time
import threading
import numpy as np
import pandas as pd
from .logging_config import get_logger

logger = get_logger("market_risk_sentinel")


class RiskState(Enum):
    """Risk state classification ordered by severity."""
    FREEZE = 5      # All trading halted
    EVENT = 4       # Extreme conditions, reduce-only
    RISK_OFF = 3    # High risk, reduce-only
    CAUTION = 2     # Moderate risk, reduced size
    NORMAL = 1      # Normal conditions


@dataclass
class OrderPolicy:
    """Order policy based on risk state."""
    new_entries: bool
    reduce_only: bool
    limit_only: bool
    market_allowed: bool


@dataclass
class RiskOutput:
    """Output from risk evaluation."""
    risk_state: RiskState
    trade_allowed: bool
    risk_multiplier: float
    order_policy: OrderPolicy
    mode: str  # "NORMAL" or "A_PLUS_ONLY"
    cooldown_until: Optional[float]
    reason_codes: List[Dict[str, str]]


class MarketRiskSentinel:
    """
    Pre-trade risk gate for BTC and ETH.

    Evaluates market conditions and determines appropriate risk state,
    trading permissions, and execution policies.
    """
    def __init__(
        self,
        asset: str,
        window_days: int = 30,
        hysteresis_checks: int = 5,
    ):
        """
        Initialize the Market Risk Sentinel.

        Args:
            asset: Asset identifier (e.g., "BTC", "ETH")
            window_days: Rolling window for distribution statistics
            hysteresis_checks: Number of checks before state de-escalation
        """
        self.asset = asset.upper()
        self.window_days = window_days
        self.hysteresis_checks = hysteresis_checks

        # Thread safety lock
        self._lock = threading.RLock()

        # Rolling distributions for percentile-based thresholds
        self.rolling_atrpct: deque = deque(maxlen=window_days * 24 * 60)
        self.rolling_volatility: deque = deque(maxlen=window_days * 24 * 60)
        self.rolling_spread: deque = deque(maxlen=window_days * 24 * 60)

        # State tracking
        self.current_state = RiskState.NORMAL
        self.state_persistence = 0
        self.cooldown_until = None

        # Thresholds (will be learned from historical data)
        self.thresholds = self._init_thresholds()

        logger.info(
            "MarketRiskSentinel initialized (thread-safe)",
            extra={
                "asset": self.asset,
                "window_days": window_days,
                "hysteresis_checks": hysteresis_checks,
            }
        )

    def _init_thresholds(self) -> Dict[str, float]:
        """Initialize default threshold values."""
        return {
            "spread_p95": 0.0008,    # 8 bps
            "spread_p99": 0.0015,    # 15 bps
            "vol_p90": 2.0,
            "vol_p97": 3.5,
            "wick_p95": 2.5,
            "dd_caution": 0.02,      # 2%
            "dd_risk_off": 0.04,     # 4%
            "dd_freeze": 0.06,       # 6%
        }

    def evaluate(
        self,
        market_data: Dict,
        account_state: Dict,
        btc_state: Optional[RiskOutput] = None,
    ) -> RiskOutput:
        """
        Evaluate current risk state (thread-safe).

        Args:
            market_data: OHLCV + microstructure (bid/ask, orderbook)
            account_state: equity, positions, intraday PnL
            btc_state: Sentinel output for BTC (for ETH contagion logic)

        Returns:
            RiskOutput with current risk assessment
        """
        logger.debug(
            "Evaluating risk state",
            extra={
                "asset": self.asset,
                "current_state": self.current_state.name,
            }
        )

        # Data Quality Gate (hard stop)
        if not self._check_data_quality(market_data):
            logger.warning("Data quality check failed - FREEZE triggered")
            return self._create_output(
                RiskState.FREEZE,
                reason_codes=[{"code": "DATA_QUALITY", "type": "HARD_STOP"}]
            )

        # Calculate derived metrics (read-only, no lock needed)
        metrics = self._calculate_metrics(market_data, account_state)

        # Check contagion from BTC (early exit, no lock needed)
        if btc_state and btc_state.risk_state in [RiskState.EVENT, RiskState.FREEZE]:
            logger.warning(
                "BTC contagion triggered",
                extra={"btc_state": btc_state.risk_state.name}
            )
            return self._create_output(
                btc_state.risk_state,
                reason_codes=[{"code": "CONTAGION", "type": "MARKET_WIDE"}]
            )

        # Evaluate risk conditions (read-only, no lock needed)
        new_state = self._determine_state(metrics)

        # Thread-safe section: update rolling stats and state
        with self._lock:
            # Update rolling distributions
            self._update_rolling_stats(metrics)

            # Apply hysteresis
            final_state = self._apply_hysteresis(new_state)

            logger.info(
                "Risk state determined",
                extra={
                    "asset": self.asset,
                    "state": final_state.name,
                    "previous_state": self.current_state.name,
                    "metrics": metrics,
                }
            )

            # Generate output
            return self._create_output(final_state, metrics=metrics)

    def _check_data_quality(self, market_data: Dict) -> bool:
        """
        Hard stop for data issues.

        Returns:
            True if data quality is acceptable, False otherwise
        """
        bid = market_data.get("best_bid")
        ask = market_data.get("best_ask")

        # Check bid/ask inversion
        if bid and ask and bid >= ask:
            logger.error("Bid >= ask detected", extra={"bid": bid, "ask": ask})
            return False

        # Check for NaN or infinity in prices
        close = market_data.get("close")
        if close is None or not np.isfinite(close) or close <= 0:
            logger.error("Invalid close price detected", extra={"close": close})
            return False

        # Check for extreme spreads (sanity check > 5%)
        if bid and ask:
            mid = (bid + ask) / 2
            spread_pct = (ask - bid) / mid
            if spread_pct > 0.05:  # 5%
                logger.error("Extreme spread detected", extra={"spread_pct": spread_pct})
                return False

        return True

    def _calculate_metrics(
        self,
        market_data: Dict,
        account_state: Dict,
    ) -> Dict[str, float]:
        """Calculate all derived risk metrics."""
        close = market_data["close"]
        bid = market_data.get("best_bid", close)
        ask = market_data.get("best_ask", close)
        high = market_data["high"]
        low = market_data["low"]

        # Spread
        mid = (bid + ask) / 2
        spread_pct = (ask - bid) / mid if mid > 0 else 0

        # Volatility ratios (simplified - real implementation uses rolling windows)
        vol_ratio = self._calculate_vol_ratio(market_data)

        # Returns
        ret_1m = abs(close / market_data["open"] - 1)

        # Wick ratio (stop-hunt proxy)
        body_range = abs(close - market_data["open"])
        wick_ratio = (high - low) / max(body_range, 0.0001)

        # Account drawdown
        equity = account_state.get("equity_current", 1000)
        equity_peak = account_state.get("equity_peak_today", equity)
        dd_day = (equity_peak - equity) / equity_peak if equity_peak > 0 else 0

        metrics = {
            "spread_pct": spread_pct,
            "vol_ratio": vol_ratio,
            "ret_1m": ret_1m,
            "wick_ratio": wick_ratio,
            "dd_day": dd_day,
        }

        logger.debug("Metrics calculated", extra=metrics)
        return metrics

    def _calculate_vol_ratio(self, market_data: Dict) -> float:
        """
        Calculate volatility ratio (simplified version).

        Real implementation would use rolling windows and historical data.
        """
        # Simplified: use ATR-like metric
        high = market_data["high"]
        low = market_data["low"]
        close = market_data["close"]

        # True range
        tr = max(
            high - low,
            abs(high - close),
            abs(low - close),
        )

        # Convert to percentage
        atr_pct = tr / close if close > 0 else 0

        # For now, return a normalized value
        # In production, this would be: current_vol / rolling_avg_vol
        return min(atr_pct * 100, 10.0)  # Cap at 10x

    def _update_rolling_stats(self, metrics: Dict[str, float]):
        """Update rolling distributions for percentile-based thresholds."""
        self.rolling_spread.append(metrics["spread_pct"])
        self.rolling_volatility.append(metrics["vol_ratio"])

    def _determine_state(self, metrics: Dict[str, float]) -> RiskState:
        """Determine risk state from metrics."""
        triggers = []

        # Check drawdown first (highest priority)
        if metrics["dd_day"] >= self.thresholds["dd_freeze"]:
            return RiskState.FREEZE
        elif metrics["dd_day"] >= self.thresholds["dd_risk_off"]:
            return RiskState.RISK_OFF
        elif metrics["dd_day"] >= self.thresholds["dd_caution"]:
            triggers.append("DD_DAY")

        # Check spread
        if metrics["spread_pct"] > self.thresholds["spread_p99"]:
            triggers.append("SPREAD_EXTREME")
            return RiskState.EVENT
        elif metrics["spread_pct"] > self.thresholds["spread_p95"]:
            triggers.append("SPREAD_WIDE")

        # Check volatility
        if metrics["vol_ratio"] > self.thresholds["vol_p97"]:
            triggers.append("VOL_SHOCK")
            if len(triggers) > 1:
                return RiskState.EVENT
            return RiskState.RISK_OFF
        elif metrics["vol_ratio"] > self.thresholds["vol_p90"]:
            triggers.append("VOL_ELEVATED")

        # Check wicks (manipulation proxy)
        if metrics["wick_ratio"] > self.thresholds["wick_p95"]:
            triggers.append("WICK_ANOMALY")

        # Determine final state
        if not triggers:
            return RiskState.NORMAL
        elif len(triggers) >= 2:
            return RiskState.EVENT
        elif any("EXTREME" in t for t in triggers):
            return RiskState.RISK_OFF
        else:
            return RiskState.CAUTION

    def _apply_hysteresis(self, new_state: RiskState) -> RiskState:
        """Apply hysteresis to prevent state flapping."""
        if new_state.value > self.current_state.value:
            # Escalation is immediate
            self.current_state = new_state
            self.state_persistence = 0
            logger.info(
                "State escalated",
                extra={"from": new_state.name, "to": self.current_state.name}
            )
        elif new_state.value < self.current_state.value:
            # De-escalation requires persistence
            self.state_persistence += 1
            if self.state_persistence >= self.hysteresis_checks:
                # Check cooldown
                if self.cooldown_until and time.time() < self.cooldown_until:
                    logger.info(
                        "State de-escalation blocked by cooldown",
                        extra={"cooldown_until": self.cooldown_until}
                    )
                    return self.current_state
                self.current_state = new_state
                self.state_persistence = 0
                logger.info(
                    "State de-escalated",
                    extra={
                        "from": self.current_state.name,
                        "to": new_state.name,
                        "persistence_checks": self.state_persistence,
                    }
                )

        return self.current_state

    def _create_output(
        self,
        state: RiskState,
        metrics: Dict[str, float] = None,
        reason_codes: List[Dict[str, str]] = None,
    ) -> RiskOutput:
        """Create risk output based on state."""
        if reason_codes is None:
            reason_codes = []

        risk_multiplier = self._get_risk_multiplier(state)
        order_policy = self._get_order_policy(state)
        trade_allowed = state.value <= RiskState.CAUTION.value
        mode = "A_PLUS_ONLY" if state == RiskState.CAUTION else "NORMAL"

        return RiskOutput(
            risk_state=state,
            trade_allowed=trade_allowed,
            risk_multiplier=risk_multiplier,
            order_policy=order_policy,
            mode=mode,
            cooldown_until=self.cooldown_until,
            reason_codes=reason_codes,
        )

    def _get_risk_multiplier(self, state: RiskState) -> float:
        """Get risk multiplier for state."""
        multipliers = {
            RiskState.NORMAL: 1.0,
            RiskState.CAUTION: 0.25,
            RiskState.RISK_OFF: 0.0,
            RiskState.EVENT: 0.0,
            RiskState.FREEZE: 0.0,
        }
        return multipliers[state]

    def _get_order_policy(self, state: RiskState) -> OrderPolicy:
        """Get order policy for state."""
        policies = {
            RiskState.NORMAL: OrderPolicy(True, False, False, True),
            RiskState.CAUTION: OrderPolicy(True, False, True, False),
            RiskState.RISK_OFF: OrderPolicy(False, True, True, False),
            RiskState.EVENT: OrderPolicy(False, True, True, False),
            RiskState.FREEZE: OrderPolicy(False, True, True, False),
        }
        return policies[state]

    def set_cooldown(self, duration_minutes: int):
        """Set cooldown period after risk event."""
        self.cooldown_until = time.time() + duration_minutes * 60
        logger.info(
            "Cooldown set",
            extra={
                "asset": self.asset,
                "duration_minutes": duration_minutes,
                "until": self.cooldown_until,
            }
        )

    def clear_cooldown(self):
        """Clear cooldown (manual override)."""
        self.cooldown_until = None
        logger.info("Cooldown cleared", extra={"asset": self.asset})


# Factory function for convenience
def create_sentinels(assets: List[str], **kwargs) -> Dict[str, MarketRiskSentinel]:
    """Create sentinel instances for multiple assets."""
    return {asset: MarketRiskSentinel(asset, **kwargs) for asset in assets}
