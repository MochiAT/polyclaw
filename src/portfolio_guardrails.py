"""
Portfolio Guardrails - Portfolio-level risk limits with simplified state management.

This module enforces portfolio-level risk limits that override individual strategies.
Its objective is to prevent ruin, control drawdowns, and stop the system from
self-destructing during bad streaks.

Simplified implementation: Direct limit checks without complex state machines.
Thread Safety: All public methods are thread-safe via internal locks.
"""
from dataclasses import dataclass
from enum import Enum
from typing import Optional, List, Dict, Tuple
import threading

from src.logging_config import get_logger

logger = get_logger("portfolio_guardrails")


class PortfolioState(Enum):
    """Portfolio state classification ordered by severity."""
    NORMAL = 1      # Normal trading
    REDUCE_RISK = 2 # Reduced size allowed
    STOP_TRADING = 3 # No new entries, reduce-only
    FREEZE = 4      # All trading halted


@dataclass
class PortfolioLimits:
    """Risk limits for portfolio guardrails."""
    max_drawdown_daily: float = 0.02      # 2% daily drawdown
    max_position_size: float = 0.10       # 10% of equity per position
    max_total_exposure: float = 0.30      # 30% total exposure to markets


class PortfolioGuardrails:
    """
    Simplified portfolio guardrails with direct limit checks.

    Enforces drawdown limits, position size limits, and total exposure limits.
    Returns simple risk states (NORMAL, REDUCE_RISK, STOP_TRADING, FREEZE).
    """
    def __init__(
        self,
        limits: Optional[PortfolioLimits] = None,
    ):
        """
        Initialize Portfolio Guardrails.

        Args:
            limits: Optional PortfolioLimits configuration
        """
        self.limits = limits or PortfolioLimits()

        # Thread safety lock
        self._lock = threading.RLock()

        # Current state
        self.current_state = PortfolioState.NORMAL

        # Track peaks for drawdown calculation
        self.equity_peak_daily = None

        logger.info(
            "PortfolioGuardrails initialized (thread-safe)",
            extra={
                "max_drawdown_daily": self.limits.max_drawdown_daily,
                "max_position_size": self.limits.max_position_size,
                "max_total_exposure": self.limits.max_total_exposure,
            }
        )

    def check_drawdown(
        self,
        equity: float,
        equity_peak: Optional[float] = None,
    ) -> PortfolioState:
        """
        Check if drawdown exceeds limits (thread-safe).

        Args:
            equity: Current equity
            equity_peak: Peak equity (uses internal tracking if not provided)

        Returns:
            PortfolioState based on drawdown severity
        """
        with self._lock:
            # Update internal peak tracking
            if equity_peak is None:
                if self.equity_peak_daily is None:
                    self.equity_peak_daily = equity
                else:
                    self.equity_peak_daily = max(self.equity_peak_daily, equity)
                peak = self.equity_peak_daily
            else:
                peak = equity_peak

            # Calculate daily drawdown
            if peak > 0:
                drawdown = (peak - equity) / peak
            else:
                drawdown = 0.0

            logger.debug(
                "Drawdown check",
                extra={
                    "equity": equity,
                    "equity_peak": peak,
                    "drawdown": drawdown,
                }
            )

            # Determine state based on drawdown thresholds
            # Using simplified 3-tier threshold approach:
            # - 2x max_drawdown_daily -> REDUCE_RISK
            # - 3x max_drawdown_daily -> STOP_TRADING
            # - 4x max_drawdown_daily -> FREEZE

            if drawdown >= self.limits.max_drawdown_daily * 4:
                self.current_state = PortfolioState.FREEZE
                logger.warning(
                    "FREEZE triggered by drawdown",
                    extra={
                        "drawdown": drawdown,
                        "threshold": self.limits.max_drawdown_daily * 4,
                    }
                )
            elif drawdown >= self.limits.max_drawdown_daily * 3:
                self.current_state = PortfolioState.STOP_TRADING
                logger.warning(
                    "STOP_TRADING triggered by drawdown",
                    extra={
                        "drawdown": drawdown,
                        "threshold": self.limits.max_drawdown_daily * 3,
                    }
                )
            elif drawdown >= self.limits.max_drawdown_daily * 2:
                self.current_state = PortfolioState.REDUCE_RISK
                logger.warning(
                    "REDUCE_RISK triggered by drawdown",
                    extra={
                        "drawdown": drawdown,
                        "threshold": self.limits.max_drawdown_daily * 2,
                    }
                )
            else:
                # Drawdown is within acceptable limits
                if self.current_state not in [PortfolioState.STOP_TRADING, PortfolioState.FREEZE]:
                    self.current_state = PortfolioState.NORMAL

            return self.current_state

    def check_position_size(self, size: float, equity: float) -> bool:
        """
        Check if position size is within limits (thread-safe).

        Args:
            size: Position size (in currency units)
            equity: Current equity

        Returns:
            True if position size is acceptable, False otherwise
        """
        with self._lock:
            if equity <= 0:
                logger.warning("Invalid equity for position size check", extra={"equity": equity})
                return False

            # Calculate position size as percentage of equity
            position_pct = size / equity

            is_valid = position_pct <= self.limits.max_position_size

            logger.debug(
                "Position size check",
                extra={
                    "size": size,
                    "equity": equity,
                    "position_pct": position_pct,
                    "max_position_pct": self.limits.max_position_size,
                    "valid": is_valid,
                }
            )

            if not is_valid:
                logger.warning(
                    "Position size exceeds limit",
                    extra={
                        "position_pct": position_pct,
                        "max_position_pct": self.limits.max_position_size,
                    }
                )

            return is_valid

    def check_exposure(self, exposure: float, equity: float) -> bool:
        """
        Check if total exposure is within limits (thread-safe).

        Args:
            exposure: Total exposure (in currency units)
            equity: Current equity

        Returns:
            True if exposure is acceptable, False otherwise
        """
        with self._lock:
            if equity <= 0:
                logger.warning("Invalid equity for exposure check", extra={"equity": equity})
                return False

            # Calculate exposure as percentage of equity
            exposure_pct = exposure / equity

            is_valid = exposure_pct <= self.limits.max_total_exposure

            logger.debug(
                "Exposure check",
                extra={
                    "exposure": exposure,
                    "equity": equity,
                    "exposure_pct": exposure_pct,
                    "max_exposure_pct": self.limits.max_total_exposure,
                    "valid": is_valid,
                }
            )

            if not is_valid:
                logger.warning(
                    "Total exposure exceeds limit",
                    extra={
                        "exposure_pct": exposure_pct,
                        "max_exposure_pct": self.limits.max_total_exposure,
                    }
                )

            return is_valid

    def get_risk_multiplier(self) -> float:
        """
        Get risk multiplier based on current state (thread-safe).

        Returns:
            Risk multiplier: 1.0 (NORMAL), 0.5 (REDUCE_RISK), 0.0 (STOP_TRADING/FREEZE)
        """
        with self._lock:
            multipliers = {
                PortfolioState.NORMAL: 1.0,
                PortfolioState.REDUCE_RISK: 0.5,
                PortfolioState.STOP_TRADING: 0.0,
                PortfolioState.FREEZE: 0.0,
            }
            return multipliers[self.current_state]

    def evaluate_all(
        self,
        equity: float,
        equity_peak: Optional[float] = None,
        position_size: Optional[float] = None,
        total_exposure: Optional[float] = None,
    ) -> Dict[str, any]:
        """
        Evaluate all guardrails and return comprehensive result (thread-safe).

        Args:
            equity: Current equity
            equity_peak: Peak equity (optional)
            position_size: New position size to check (optional)
            total_exposure: Total exposure after new position (optional)

        Returns:
            Dictionary with state, risk_multiplier, and individual check results
        """
        with self._lock:
            # Check drawdown (always)
            state = self.check_drawdown(equity, equity_peak)

            # Check position size if provided
            position_valid = True
            if position_size is not None:
                position_valid = self.check_position_size(position_size, equity)

            # Check exposure if provided
            exposure_valid = True
            if total_exposure is not None:
                exposure_valid = self.check_exposure(total_exposure, equity)

            # Overall decision: all checks must pass
            all_valid = (
                state in [PortfolioState.NORMAL, PortfolioState.REDUCE_RISK]
                and position_valid
                and exposure_valid
            )

            result = {
                "state": state,
                "state_name": state.name,
                "risk_multiplier": self.get_risk_multiplier(),
                "all_valid": all_valid,
                "drawdown_valid": state in [PortfolioState.NORMAL, PortfolioState.REDUCE_RISK],
                "position_valid": position_valid,
                "exposure_valid": exposure_valid,
                "limits": {
                    "max_drawdown_daily": self.limits.max_drawdown_daily,
                    "max_position_size": self.limits.max_position_size,
                    "max_total_exposure": self.limits.max_total_exposure,
                }
            }

            logger.info(
                "Portfolio guardrails evaluated",
                extra=result
            )

            return result

    def reset_peak_tracking(self):
        """Reset peak tracking (e.g., at start of new day) (thread-safe)."""
        with self._lock:
            self.equity_peak_daily = None
            logger.info("Equity peak tracking reset")

    def get_current_state(self) -> PortfolioState:
        """Get current portfolio state (thread-safe)."""
        with self._lock:
            return self.current_state


# Factory function for convenience
def create_guardrails(**kwargs) -> PortfolioGuardrails:
    """Create a guardrails instance with optional configuration."""
    return PortfolioGuardrails(**kwargs)
