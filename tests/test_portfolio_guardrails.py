"""
Unit tests for Portfolio Guardrails.
"""
import pytest
from src.portfolio_guardrails import (
    PortfolioGuardrails,
    PortfolioLimits,
    PortfolioState,
    create_guardrails,
)


@pytest.fixture
def guardrails():
    """Create a test guardrails instance."""
    return PortfolioGuardrails()


@pytest.fixture
def custom_limits():
    """Create custom limits for testing."""
    return PortfolioLimits(
        max_drawdown_daily=0.03,  # 3%
        max_position_size=0.15,   # 15%
        max_total_exposure=0.40,  # 40%
    )


class TestPortfolioLimits:
    """Test PortfolioLimits dataclass."""

    def test_default_limits(self):
        """Test default limit values."""
        limits = PortfolioLimits()

        assert limits.max_drawdown_daily == 0.02      # 2%
        assert limits.max_position_size == 0.10       # 10%
        assert limits.max_total_exposure == 0.30      # 30%

    def test_custom_limits(self, custom_limits):
        """Test custom limit values."""
        assert custom_limits.max_drawdown_daily == 0.03
        assert custom_limits.max_position_size == 0.15
        assert custom_limits.max_total_exposure == 0.40

    def test_guardrails_with_custom_limits(self, custom_limits):
        """Test guardrails with custom limits."""
        guardrails = PortfolioGuardrails(limits=custom_limits)

        assert guardrails.limits.max_drawdown_daily == 0.03
        assert guardrails.limits.max_position_size == 0.15
        assert guardrails.limits.max_total_exposure == 0.40


class TestPortfolioGuardrailsInitialization:
    """Test PortfolioGuardrails initialization."""

    def test_initialization_default(self, guardrails):
        """Test initialization with default limits."""
        assert guardrails.current_state == PortfolioState.NORMAL
        assert guardrails.equity_peak_daily is None

    def test_initialization_custom_limits(self, custom_limits):
        """Test initialization with custom limits."""
        guardrails = PortfolioGuardrails(limits=custom_limits)

        assert guardrails.current_state == PortfolioState.NORMAL
        assert guardrails.limits == custom_limits

    def test_create_guardrails_factory(self):
        """Test factory function for creating guardrails."""
        guardrails = create_guardrails()

        assert isinstance(guardrails, PortfolioGuardrails)
        assert guardrails.current_state == PortfolioState.NORMAL


class TestCheckDrawdown:
    """Test drawdown checking."""

    def test_drawdown_normal_state(self, guardrails):
        """Test drawdown within normal limits."""
        equity = 10000.0
        equity_peak = 10000.0

        state = guardrails.check_drawdown(equity, equity_peak)

        assert state == PortfolioState.NORMAL

    def test_drawdown_reduce_risk_state(self, guardrails):
        """Test drawdown triggering REDUCE_RISK state (4% = 2x 2%)."""
        equity = 9600.0
        equity_peak = 10000.0

        state = guardrails.check_drawdown(equity, equity_peak)

        assert state == PortfolioState.REDUCE_RISK

    def test_drawdown_stop_trading_state(self, guardrails):
        """Test drawdown triggering STOP_TRADING state (6% = 3x 2%)."""
        equity = 9400.0
        equity_peak = 10000.0

        state = guardrails.check_drawdown(equity, equity_peak)

        assert state == PortfolioState.STOP_TRADING

    def test_drawdown_freeze_state(self, guardrails):
        """Test drawdown triggering FREEZE state (8% = 4x 2%)."""
        equity = 9200.0
        equity_peak = 10000.0

        state = guardrails.check_drawdown(equity, equity_peak)

        assert state == PortfolioState.FREEZE

    def test_drawdown_internal_peak_tracking(self, guardrails):
        """Test internal peak tracking when equity_peak is not provided."""
        # First call sets the peak
        guardrails.check_drawdown(10000.0)

        # Second call uses internal peak
        state1 = guardrails.check_drawdown(9800.0)
        assert state1 == PortfolioState.NORMAL  # 2% drawdown = normal

        state2 = guardrails.check_drawdown(9500.0)
        assert state2 == PortfolioState.REDUCE_RISK  # 5% drawdown

    def test_drawdown_peak_updates(self, guardrails):
        """Test that peak updates when equity increases."""
        guardrails.check_drawdown(10000.0)
        state1 = guardrails.check_drawdown(9500.0)
        assert state1 == PortfolioState.REDUCE_RISK

        # Equity recovers to new peak
        state2 = guardrails.check_drawdown(10500.0)
        assert state2 == PortfolioState.NORMAL
        assert guardrails.equity_peak_daily == 10500.0

    def test_drawdown_zero_equity_peak(self, guardrails):
        """Test drawdown with zero equity peak."""
        state = guardrails.check_drawdown(10000.0, 0.0)

        # Should handle gracefully without division by zero
        assert state == PortfolioState.NORMAL


class TestCheckPositionSize:
    """Test position size checking."""

    def test_position_size_within_limit(self, guardrails):
        """Test position size within limit (10% of equity)."""
        size = 900.0
        equity = 10000.0

        is_valid = guardrails.check_position_size(size, equity)

        assert is_valid is True

    def test_position_size_at_limit(self, guardrails):
        """Test position size exactly at limit (10% of equity)."""
        size = 1000.0
        equity = 10000.0

        is_valid = guardrails.check_position_size(size, equity)

        assert is_valid is True

    def test_position_size_exceeds_limit(self, guardrails):
        """Test position size exceeds limit (15% > 10% of equity)."""
        size = 1500.0
        equity = 10000.0

        is_valid = guardrails.check_position_size(size, equity)

        assert is_valid is False

    def test_position_size_invalid_equity(self, guardrails):
        """Test position size with invalid equity."""
        is_valid = guardrails.check_position_size(100.0, 0.0)

        assert is_valid is False

    def test_position_size_negative_equity(self, guardrails):
        """Test position size with negative equity."""
        is_valid = guardrails.check_position_size(100.0, -100.0)

        assert is_valid is False


class TestCheckExposure:
    """Test total exposure checking."""

    def test_exposure_within_limit(self, guardrails):
        """Test exposure within limit (30% of equity)."""
        exposure = 2500.0
        equity = 10000.0

        is_valid = guardrails.check_exposure(exposure, equity)

        assert is_valid is True

    def test_exposure_at_limit(self, guardrails):
        """Test exposure exactly at limit (30% of equity)."""
        exposure = 3000.0
        equity = 10000.0

        is_valid = guardrails.check_exposure(exposure, equity)

        assert is_valid is True

    def test_exposure_exceeds_limit(self, guardrails):
        """Test exposure exceeds limit (40% > 30% of equity)."""
        exposure = 4000.0
        equity = 10000.0

        is_valid = guardrails.check_exposure(exposure, equity)

        assert is_valid is False

    def test_exposure_invalid_equity(self, guardrails):
        """Test exposure with invalid equity."""
        is_valid = guardrails.check_exposure(1000.0, 0.0)

        assert is_valid is False


class TestGetRiskMultiplier:
    """Test risk multiplier retrieval."""

    def test_risk_multiplier_normal(self, guardrails):
        """Test risk multiplier in NORMAL state."""
        guardrails.current_state = PortfolioState.NORMAL

        multiplier = guardrails.get_risk_multiplier()

        assert multiplier == 1.0

    def test_risk_multiplier_reduce_risk(self, guardrails):
        """Test risk multiplier in REDUCE_RISK state."""
        guardrails.current_state = PortfolioState.REDUCE_RISK

        multiplier = guardrails.get_risk_multiplier()

        assert multiplier == 0.5

    def test_risk_multiplier_stop_trading(self, guardrails):
        """Test risk multiplier in STOP_TRADING state."""
        guardrails.current_state = PortfolioState.STOP_TRADING

        multiplier = guardrails.get_risk_multiplier()

        assert multiplier == 0.0

    def test_risk_multiplier_freeze(self, guardrails):
        """Test risk multiplier in FREEZE state."""
        guardrails.current_state = PortfolioState.FREEZE

        multiplier = guardrails.get_risk_multiplier()

        assert multiplier == 0.0


class TestEvaluateAll:
    """Test comprehensive evaluation of all guardrails."""

    def test_evaluate_all_normal(self, guardrails):
        """Test evaluation with all checks passing."""
        result = guardrails.evaluate_all(
            equity=10000.0,
            equity_peak=10000.0,
            position_size=900.0,
            total_exposure=2500.0,
        )

        assert result["state"] == PortfolioState.NORMAL
        assert result["state_name"] == "NORMAL"
        assert result["risk_multiplier"] == 1.0
        assert result["all_valid"] is True
        assert result["drawdown_valid"] is True
        assert result["position_valid"] is True
        assert result["exposure_valid"] is True

    def test_evaluate_all_position_too_large(self, guardrails):
        """Test evaluation with position size exceeding limit."""
        result = guardrails.evaluate_all(
            equity=10000.0,
            equity_peak=10000.0,
            position_size=1500.0,  # 15% > 10%
            total_exposure=2500.0,
        )

        assert result["all_valid"] is False
        assert result["position_valid"] is False
        assert result["exposure_valid"] is True

    def test_evaluate_all_exposure_too_high(self, guardrails):
        """Test evaluation with total exposure exceeding limit."""
        result = guardrails.evaluate_all(
            equity=10000.0,
            equity_peak=10000.0,
            position_size=900.0,
            total_exposure=4000.0,  # 40% > 30%
        )

        assert result["all_valid"] is False
        assert result["position_valid"] is True
        assert result["exposure_valid"] is False

    def test_evaluate_all_drawdown_stop_trading(self, guardrails):
        """Test evaluation with drawdown in STOP_TRADING state."""
        result = guardrails.evaluate_all(
            equity=9400.0,  # 6% drawdown = STOP_TRADING
            equity_peak=10000.0,
            position_size=900.0,
            total_exposure=2500.0,
        )

        assert result["state"] == PortfolioState.STOP_TRADING
        assert result["all_valid"] is False
        assert result["drawdown_valid"] is False

    def test_evaluate_all_optional_params(self, guardrails):
        """Test evaluation with optional parameters omitted."""
        result = guardrails.evaluate_all(
            equity=10000.0,
            equity_peak=10000.0,
        )

        # Position and exposure checks should be True when omitted
        assert result["all_valid"] is True
        assert result["position_valid"] is True
        assert result["exposure_valid"] is True


class TestResetPeakTracking:
    """Test peak tracking reset functionality."""

    def test_reset_peak_tracking(self, guardrails):
        """Test resetting peak tracking."""
        # Set a peak
        guardrails.check_drawdown(10000.0)
        assert guardrails.equity_peak_daily == 10000.0

        # Reset
        guardrails.reset_peak_tracking()
        assert guardrails.equity_peak_daily is None

        # Next call sets new peak
        guardrails.check_drawdown(9500.0)
        assert guardrails.equity_peak_daily == 9500.0


class TestGetCurrentState:
    """Test current state retrieval."""

    def test_get_current_state(self, guardrails):
        """Test getting current state."""
        state = guardrails.get_current_state()

        assert state == PortfolioState.NORMAL
        assert isinstance(state, PortfolioState)

    def test_get_current_state_after_drawdown(self, guardrails):
        """Test getting current state after drawdown check."""
        guardrails.check_drawdown(9600.0, 10000.0)  # REDUCE_RISK

        state = guardrails.get_current_state()

        assert state == PortfolioState.REDUCE_RISK


class TestThreadSafety:
    """Test thread safety of guardrails operations."""

    def test_concurrent_drawdown_checks(self, guardrails):
        """Test concurrent drawdown checks don't cause race conditions."""
        import threading

        results = []

        def check_drawdown(equity, peak):
            state = guardrails.check_drawdown(equity, peak)
            results.append(state)

        threads = [
            threading.Thread(target=check_drawdown, args=(10000.0, 10000.0)),
            threading.Thread(target=check_drawdown, args=(9500.0, 10000.0)),
            threading.Thread(target=check_drawdown, args=(9000.0, 10000.0)),
        ]

        for thread in threads:
            thread.start()

        for thread in threads:
            thread.join()

        # All checks should complete without errors
        assert len(results) == 3

    def test_concurrent_position_checks(self, guardrails):
        """Test concurrent position size checks don't cause race conditions."""
        import threading

        results = []

        def check_position(size, equity):
            valid = guardrails.check_position_size(size, equity)
            results.append(valid)

        threads = [
            threading.Thread(target=check_position, args=(900.0, 10000.0)),
            threading.Thread(target=check_position, args=(1100.0, 10000.0)),
            threading.Thread(target=check_position, args=(500.0, 10000.0)),
        ]

        for thread in threads:
            thread.start()

        for thread in threads:
            thread.join()

        # All checks should complete without errors
        assert len(results) == 3


class TestPortfolioState:
    """Test PortfolioState enum."""

    def test_state_ordering(self):
        """Test that states are ordered by severity."""
        assert PortfolioState.FREEZE.value > PortfolioState.STOP_TRADING.value
        assert PortfolioState.STOP_TRADING.value > PortfolioState.REDUCE_RISK.value
        assert PortfolioState.REDUCE_RISK.value > PortfolioState.NORMAL.value


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
