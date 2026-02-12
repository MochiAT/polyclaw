"""
Unit tests for Market Risk Sentinel.
"""
import pytest
import time
from src.market_risk_sentinel import (
    MarketRiskSentinel,
    RiskState,
    OrderPolicy,
    RiskOutput,
)


@pytest.fixture
def sentinel():
    """Create a test sentinel instance."""
    return MarketRiskSentinel(asset="BTC", window_days=1, hysteresis_checks=2)


@pytest.fixture
def sample_market_data():
    """Create sample market data."""
    return {
        "open": 50000.0,
        "high": 50020.0,  # Reduced high to minimize wick ratio
        "low": 49980.0,    # Raised low to minimize wick ratio
        "close": 50050.0,  # Different from open to create more variance
        "best_bid": 50045.0,
        "best_ask": 50055.0,
    }


@pytest.fixture
def sample_account_state():
    """Create sample account state."""
    return {
        "equity_current": 10000.0,
        "equity_peak_today": 10010.0,  # Reduced drawdown from ~2% to ~0.1% for NORMAL state
        "open_positions": {"BTC": 0.1},
        "intraday_pnl": -200.0,
    }


class TestMarketRiskSentinel:
    """Test cases for MarketRiskSentinel."""

    def test_initialization(self, sentinel):
        """Test sentinel initialization."""
        assert sentinel.asset == "BTC"
        assert sentinel.current_state == RiskState.NORMAL
        assert sentinel.state_persistence == 0
        assert sentinel.cooldown_until is None

    def test_data_quality_check_valid(self, sentinel, sample_market_data):
        """Test data quality check with valid data."""
        assert sentinel._check_data_quality(sample_market_data) is True

    def test_data_quality_check_invalid_bid_ask(self, sentinel):
        """Test data quality check with invalid bid/ask."""
        invalid_data = {
            "open": 50000.0,
            "high": 50100.0,
            "low": 49900.0,
            "close": 50050.0,
            "best_bid": 50060.0,  # Higher than ask
            "best_ask": 50055.0,
        }
        assert sentinel._check_data_quality(invalid_data) is False

    def test_data_quality_check_missing_close(self, sentinel):
        """Test data quality check with missing close price."""
        invalid_data = {
            "open": 50000.0,
            "high": 50100.0,
            "low": 49900.0,
            "close": None,
        }
        assert sentinel._check_data_quality(invalid_data) is False

    def test_data_quality_check_extreme_spread(self, sentinel):
        """Test data quality check with extreme spread."""
        invalid_data = {
            "open": 50000.0,
            "high": 50100.0,
            "low": 49900.0,
            "close": 50050.0,
            "best_bid": 45000.0,
            "best_ask": 55000.0,  # 20% spread
        }
        assert sentinel._check_data_quality(invalid_data) is False

    def test_evaluate_normal_conditions(self, sentinel, sample_market_data, sample_account_state):
        """Test evaluation under normal conditions."""
        result = sentinel.evaluate(sample_market_data, sample_account_state)

        assert isinstance(result, RiskOutput)
        assert result.risk_state == RiskState.NORMAL
        assert result.trade_allowed is True
        assert result.risk_multiplier == 1.0
        assert result.mode == "NORMAL"

    def test_evaluate_with_drawdown_caution(self, sentinel, sample_market_data):
        """Test evaluation with caution-level drawdown."""
        account_state = {
            "equity_current": 9800.0,
            "equity_peak_today": 10000.0,  # 2% drawdown
        }

        result = sentinel.evaluate(sample_market_data, account_state)

        assert result.risk_state == RiskState.CAUTION
        assert result.trade_allowed is True
        assert result.risk_multiplier == 0.25
        assert result.mode == "A_PLUS_ONLY"

    def test_evaluate_with_drawdown_risk_off(self, sentinel, sample_market_data):
        """Test evaluation with risk-off level drawdown."""
        account_state = {
            "equity_current": 9600.0,
            "equity_peak_today": 10000.0,  # 4% drawdown
        }

        result = sentinel.evaluate(sample_market_data, account_state)

        assert result.risk_state == RiskState.RISK_OFF
        assert result.trade_allowed is False
        assert result.risk_multiplier == 0.0

    def test_evaluate_with_drawdown_freeze(self, sentinel, sample_market_data):
        """Test evaluation with freeze-level drawdown."""
        account_state = {
            "equity_current": 9400.0,
            "equity_peak_today": 10000.0,  # 6% drawdown
        }

        result = sentinel.evaluate(sample_market_data, account_state)

        assert result.risk_state == RiskState.FREEZE
        assert result.trade_allowed is False
        assert result.risk_multiplier == 0.0

    def test_evaluate_with_wide_spread(self, sentinel):
        """Test evaluation with wide spread."""
        market_data = {
            "open": 50000.0,
            "high": 50100.0,
            "low": 49900.0,
            "close": 50050.0,
            "best_bid": 49900.0,
            "best_ask": 50200.0,  # Wide spread (~0.6%)
        }
        account_state = {
            "equity_current": 10000.0,
            "equity_peak_today": 10000.0,
        }

        result = sentinel.evaluate(market_data, account_state)

        assert result.risk_state == RiskState.EVENT
        assert result.trade_allowed is False

    def test_hysteresis_escalation_immediate(self, sentinel, sample_market_data):
        """Test that state escalation is immediate."""
        # Start at NORMAL
        assert sentinel.current_state == RiskState.NORMAL

        # Trigger CAUTION with drawdown
        account_state = {
            "equity_current": 9800.0,
            "equity_peak_today": 10000.0,
        }
        result = sentinel.evaluate(sample_market_data, account_state)

        # State should escalate immediately
        assert sentinel.current_state == RiskState.CAUTION
        assert sentinel.state_persistence == 0

    def test_hysteresis_deescalation_requires_persistence(self, sentinel, sample_market_data):
        """Test that de-escalation requires persistence."""
        # First, escalate to CAUTION
        account_state_caution = {
            "equity_current": 9800.0,
            "equity_peak_today": 10000.0,
        }
        sentinel.evaluate(sample_market_data, account_state_caution)

        assert sentinel.current_state == RiskState.CAUTION

        # Now try to de-escalate with normal account state
        account_state_normal = {
            "equity_current": 10000.0,
            "equity_peak_today": 10000.0,
        }

        # First check should not de-escalate (need 2 checks)
        result1 = sentinel.evaluate(sample_market_data, account_state_normal)
        assert sentinel.current_state == RiskState.CAUTION
        assert sentinel.state_persistence == 1

        # Second check should de-escalate
        result2 = sentinel.evaluate(sample_market_data, account_state_normal)
        assert sentinel.current_state == RiskState.NORMAL

    def test_cooldown_blocks_deescalation(self, sentinel, sample_market_data):
        """Test that cooldown blocks state de-escalation."""
        # Set cooldown
        sentinel.set_cooldown(duration_minutes=10)

        # Escalate to CAUTION
        account_state_caution = {
            "equity_current": 9800.0,
            "equity_peak_today": 10000.0,
        }
        sentinel.evaluate(sample_market_data, account_state_caution)

        # Try to de-escalate with persistence
        account_state_normal = {
            "equity_current": 10000.0,
            "equity_peak_today": 10000.0,
        }

        # Should be blocked by cooldown
        result = sentinel.evaluate(sample_market_data, account_state_normal)
        assert sentinel.current_state == RiskState.CAUTION

    def test_clear_cooldown(self, sentinel, sample_market_data):
        """Test clearing cooldown."""
        sentinel.set_cooldown(duration_minutes=10)
        assert sentinel.cooldown_until is not None

        sentinel.clear_cooldown()
        assert sentinel.cooldown_until is None

    def test_btc_contagion(self, sentinel, sample_market_data, sample_account_state):
        """Test BTC contagion to ETH."""
        # Create a BTC sentinel in FREEZE state
        btc_sentinel = MarketRiskSentinel(asset="BTC")
        btc_sentinel.current_state = RiskState.FREEZE

        # Create BTC risk output
        btc_output = RiskOutput(
            risk_state=RiskState.FREEZE,
            trade_allowed=False,
            risk_multiplier=0.0,
            order_policy=OrderPolicy(False, True, True, False),
            mode="NORMAL",
            cooldown_until=None,
            reason_codes=[],
        )

        # ETH sentinel should inherit BTC FREEZE state
        eth_sentinel = MarketRiskSentinel(asset="ETH")
        result = eth_sentinel.evaluate(sample_market_data, sample_account_state, btc_output)

        assert result.risk_state == RiskState.FREEZE
        assert result.trade_allowed is False

    def test_order_policy_normal(self, sentinel):
        """Test order policy in NORMAL state."""
        policy = sentinel._get_order_policy(RiskState.NORMAL)

        assert policy.new_entries is True
        assert policy.reduce_only is False
        assert policy.limit_only is False
        assert policy.market_allowed is True

    def test_order_policy_caution(self, sentinel):
        """Test order policy in CAUTION state."""
        policy = sentinel._get_order_policy(RiskState.CAUTION)

        assert policy.new_entries is True
        assert policy.reduce_only is False
        assert policy.limit_only is True
        assert policy.market_allowed is False

    def test_order_policy_risk_off(self, sentinel):
        """Test order policy in RISK_OFF state."""
        policy = sentinel._get_order_policy(RiskState.RISK_OFF)

        assert policy.new_entries is False
        assert policy.reduce_only is True
        assert policy.limit_only is True
        assert policy.market_allowed is False

    def test_metrics_calculation(self, sentinel, sample_market_data, sample_account_state):
        """Test metrics calculation."""
        metrics = sentinel._calculate_metrics(sample_market_data, sample_account_state)

        assert "spread_pct" in metrics
        assert "vol_ratio" in metrics
        assert "ret_1m" in metrics
        assert "wick_ratio" in metrics
        assert "dd_day" in metrics

        # Verify spread calculation
        expected_spread = (50055.0 - 50045.0) / 50050.0
        assert abs(metrics["spread_pct"] - expected_spread) < 0.0001

        # Verify drawdown calculation
        expected_dd = (10200.0 - 10000.0) / 10200.0
        assert abs(metrics["dd_day"] - expected_dd) < 0.0001


class TestRiskState:
    """Test RiskState enum."""

    def test_state_ordering(self):
        """Test that states are ordered by severity."""
        assert RiskState.FREEZE.value > RiskState.EVENT.value
        assert RiskState.EVENT.value > RiskState.RISK_OFF.value
        assert RiskState.RISK_OFF.value > RiskState.CAUTION.value
        assert RiskState.CAUTION.value > RiskState.NORMAL.value


class TestOrderPolicy:
    """Test OrderPolicy dataclass."""

    def test_order_policy_creation(self):
        """Test creating OrderPolicy."""
        policy = OrderPolicy(
            new_entries=True,
            reduce_only=False,
            limit_only=False,
            market_allowed=True,
        )

        assert policy.new_entries is True
        assert policy.reduce_only is False
        assert policy.limit_only is False
        assert policy.market_allowed is True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
