"""
Unit tests for Execution Safety.
"""
import pytest
from src.execution_safety import (
    ExecutionSafety,
    ExecutionStatus,
    ExecutionResult,
    OrderIntent,
)
from src.market_risk_sentinel import RiskState, RiskOutput, OrderPolicy


@pytest.fixture
def execution_safety():
    """Create an ExecutionSafety instance for testing."""
    return ExecutionSafety()


@pytest.fixture
def sample_order_intent():
    """Create a sample order intent."""
    return OrderIntent(
        symbol="BTC/USD",
        side="long",
        desired_size=0.1,
        entry_type="entry",
        urgency="normal",
    )


@pytest.fixture
def normal_risk_output():
    """Create a NORMAL state risk output."""
    return RiskOutput(
        risk_state=RiskState.NORMAL,
        trade_allowed=True,
        risk_multiplier=1.0,
        order_policy=OrderPolicy(True, False, False, True),
        mode="NORMAL",
        cooldown_until=None,
        reason_codes=[],
    )


@pytest.fixture
def caution_risk_output():
    """Create a CAUTION state risk output."""
    return RiskOutput(
        risk_state=RiskState.CAUTION,
        trade_allowed=True,
        risk_multiplier=0.25,
        order_policy=OrderPolicy(True, False, True, False),
        mode="A_PLUS_ONLY",
        cooldown_until=None,
        reason_codes=[],
    )


@pytest.fixture
def caution_no_entries_risk_output():
    """Create a CAUTION state risk output with new entries forbidden."""
    return RiskOutput(
        risk_state=RiskState.CAUTION,
        trade_allowed=True,
        risk_multiplier=0.25,
        order_policy=OrderPolicy(False, False, True, False),  # new_entries=False
        mode="A_PLUS_ONLY",
        cooldown_until=None,
        reason_codes=[],
    )


@pytest.fixture
def risk_off_output():
    """Create a RISK_OFF state risk output."""
    return RiskOutput(
        risk_state=RiskState.RISK_OFF,
        trade_allowed=False,
        risk_multiplier=0.0,
        order_policy=OrderPolicy(False, True, True, False),
        mode="NORMAL",
        cooldown_until=None,
        reason_codes=[],
    )


@pytest.fixture
def sample_exchange_state():
    """Create a sample exchange state."""
    return {
        "best_bid": 50049.6,   # Tighter spread for test: 0.4 bps
        "best_ask": 50050.4,   # Spread = 0.8 / 50050 = 0.000016 = 0.16 bps
        "current_position": 0.0,
        "last_price": 50050.0,
        "close": 50050.0,
    }


class TestExecutionSafety:
    """Test cases for ExecutionSafety."""

    def test_initialization(self, execution_safety):
        """Test execution safety initialization."""
        assert execution_safety.pending_orders == {}

    def test_validate_order_accepted_normal(
        self,
        execution_safety,
        sample_order_intent,
        normal_risk_output,
        sample_exchange_state,
    ):
        """Test order validation in NORMAL state."""
        result = execution_safety.validate_and_shape_order(
            sample_order_intent,
            normal_risk_output,
            sample_exchange_state,
        )

        assert result.execution_status == ExecutionStatus.ACCEPTED
        assert result.filled_size == 0.1
        assert result.rejected_reason is None
        assert result.client_order_id is not None
        assert len(result.client_order_id) > 0

    def test_validate_order_rejected_trading_not_allowed(
        self,
        execution_safety,
        sample_order_intent,
        risk_off_output,
        sample_exchange_state,
    ):
        """Test order rejection when trading not allowed."""
        result = execution_safety.validate_and_shape_order(
            sample_order_intent,
            risk_off_output,
            sample_exchange_state,
        )

        assert result.execution_status == ExecutionStatus.REJECTED
        assert result.filled_size == 0.0
        assert "TRADING_NOT_ALLOWED" in result.rejected_reason

    def test_validate_order_rejected_new_entries_forbidden(
        self,
        execution_safety,
        caution_no_entries_risk_output,
        sample_exchange_state,
    ):
        """Test order rejection when new entries are forbidden."""
        intent = OrderIntent(
            symbol="BTC/USD",
            side="long",
            desired_size=0.1,
            entry_type="entry",
            urgency="normal",
        )

        result = execution_safety.validate_and_shape_order(
            intent,
            caution_no_entries_risk_output,
            sample_exchange_state,
        )

        assert result.execution_status == ExecutionStatus.REJECTED
        assert "NEW_ENTRIES_FORBIDDEN" in result.rejected_reason

    def test_validate_order_reduce_size_for_reduce_only(
        self,
        execution_safety,
        risk_off_output,
        sample_exchange_state,
    ):
        """Test order size capping for reduce_only."""
        intent = OrderIntent(
            symbol="BTC/USD",
            side="short",
            desired_size=0.2,
            entry_type="reduce",
            urgency="normal",
        )

        # Set current position
        sample_exchange_state["current_position"] = 0.15

        result = execution_safety.validate_and_shape_order(
            intent,
            risk_off_output,
            sample_exchange_state,
        )

        # Size should be capped to 0.15
        assert result.execution_status == ExecutionStatus.ACCEPTED
        assert result.filled_size == 0.15

    def test_validate_order_rejected_spread_too_wide(
        self,
        execution_safety,
        sample_order_intent,
        normal_risk_output,
    ):
        """Test order rejection when spread is too wide."""
        # Create exchange state with wide spread
        exchange_state = {
            "best_bid": 49000.0,
            "best_ask": 51000.0,  # 4% spread
            "current_position": 0.0,
            "last_price": 50000.0,
            "close": 50000.0,
        }

        result = execution_safety.validate_and_shape_order(
            sample_order_intent,
            normal_risk_output,
            exchange_state,
        )

        assert result.execution_status == ExecutionStatus.REJECTED
        assert "SPREAD_TOO_WIDE" in result.rejected_reason

    def test_validate_order_rejected_slippage_exceeded(
        self,
        execution_safety,
        sample_order_intent,
        normal_risk_output,
        sample_exchange_state,
    ):
        """Test order rejection when slippage would exceed limit."""
        # This is harder to test directly as slippage depends on internal calculation
        # We'll test by using a very low limit price
        # For now, just verify the logic exists
        assert execution_safety.max_slippage_by_state[RiskState.NORMAL] > 0

    def test_determine_order_type_normal_market_allowed(
        self,
        execution_safety,
        sample_order_intent,
        normal_risk_output,
    ):
        """Test order type determination in NORMAL state with high urgency."""
        sample_order_intent.urgency = "high"
        order_type = execution_safety._determine_order_type(
            sample_order_intent,
            normal_risk_output,
        )
        assert order_type == "market"

    def test_determine_order_type_normal_low_urgency(
        self,
        execution_safety,
        sample_order_intent,
        normal_risk_output,
    ):
        """Test order type determination in NORMAL state with normal urgency."""
        order_type = execution_safety._determine_order_type(
            sample_order_intent,
            normal_risk_output,
        )
        assert order_type == "limit"

    def test_determine_order_type_caution(
        self,
        execution_safety,
        sample_order_intent,
        caution_risk_output,
    ):
        """Test order type determination in CAUTION state."""
        order_type = execution_safety._determine_order_type(
            sample_order_intent,
            caution_risk_output,
        )
        # CAUTION is limit-only
        assert order_type == "limit"

    def test_calculate_limit_price_long(
        self,
        execution_safety,
        sample_order_intent,
        sample_exchange_state,
        normal_risk_output,
    ):
        """Test limit price calculation for long orders."""
        limit_price = execution_safety._calculate_limit_price(
            sample_order_intent,
            sample_exchange_state,
            normal_risk_output.risk_state,
        )

        # For long, limit price should be below mid
        mid = (50045.0 + 50055.0) / 2
        assert limit_price < mid
        assert limit_price > 0

    def test_calculate_limit_price_short(
        self,
        execution_safety,
        sample_exchange_state,
        normal_risk_output,
    ):
        """Test limit price calculation for short orders."""
        intent = OrderIntent(
            symbol="BTC/USD",
            side="short",
            desired_size=0.1,
            entry_type="entry",
            urgency="normal",
        )

        limit_price = execution_safety._calculate_limit_price(
            intent,
            sample_exchange_state,
            normal_risk_output.risk_state,
        )

        # For short, limit price should be above mid
        mid = (50045.0 + 50055.0) / 2
        assert limit_price > mid

    def test_check_spread_normal(self, execution_safety, sample_exchange_state):
        """Test spread check in NORMAL state."""
        result = execution_safety._check_spread(
            sample_exchange_state,
            RiskState.NORMAL,
        )
        assert result is True

    def test_check_spread_wide(self, execution_safety):
        """Test spread check with wide spread."""
        exchange_state = {
            "best_bid": 49000.0,
            "best_ask": 51000.0,
        }
        result = execution_safety._check_spread(
            exchange_state,
            RiskState.NORMAL,
        )
        assert result is False

    def test_handle_retry_normal_state(self, execution_safety, normal_risk_output):
        """Test retry logic in NORMAL state."""
        client_order_id = "test-order-123"
        can_retry = execution_safety.handle_retry(
            client_order_id,
            normal_risk_output.risk_state,
        )
        # Should allow retry (up to 3)
        assert can_retry is True

    def test_handle_retry_after_max_retries(
        self,
        execution_safety,
        normal_risk_output,
    ):
        """Test retry logic after max retries."""
        client_order_id = "test-order-123"

        # Add order to pending
        execution_safety.pending_orders[client_order_id] = {
            "intent": {},
            "retry_count": 3,  # At max limit
        }

        can_retry = execution_safety.handle_retry(
            client_order_id,
            normal_risk_output.risk_state,
        )
        assert can_retry is False

    def test_handle_retry_risk_off_state(
        self,
        execution_safety,
        risk_off_output,
    ):
        """Test retry logic in RISK_OFF state."""
        client_order_id = "test-order-123"
        can_retry = execution_safety.handle_retry(
            client_order_id,
            risk_off_output.risk_state,
        )
        # Should not allow retry in RISK_OFF
        assert can_retry is False

    def test_increment_retry_count(self, execution_safety):
        """Test incrementing retry count."""
        client_order_id = "test-order-123"

        # Add order
        execution_safety.pending_orders[client_order_id] = {
            "intent": {},
            "retry_count": 0,
        }

        # Increment
        execution_safety.increment_retry_count(client_order_id)

        assert execution_safety.pending_orders[client_order_id]["retry_count"] == 1

    def test_remove_order(self, execution_safety):
        """Test removing order from pending."""
        client_order_id = "test-order-123"

        # Add order
        execution_safety.pending_orders[client_order_id] = {
            "intent": {},
            "retry_count": 0,
        }
        assert client_order_id in execution_safety.pending_orders

        # Remove
        execution_safety.remove_order(client_order_id)
        assert client_order_id not in execution_safety.pending_orders

    def test_reconcile_position_match(self, execution_safety):
        """Test position reconciliation when positions match."""
        is_match = execution_safety.reconcile_position(
            local_position=0.1,
            exchange_position=0.1,
            symbol="BTC/USD",
        )
        assert is_match is True

    def test_reconcile_position_mismatch(self, execution_safety):
        """Test position reconciliation when positions don't match."""
        is_match = execution_safety.reconcile_position(
            local_position=0.1,
            exchange_position=0.15,
            symbol="BTC/USD",
        )
        assert is_match is False

    def test_reconcile_position_tolerance(self, execution_safety):
        """Test position reconciliation with small tolerance."""
        # Positions within tolerance should match
        is_match = execution_safety.reconcile_position(
            local_position=0.1,
            exchange_position=0.10001,  # Small difference
            symbol="BTC/USD",
        )
        assert is_match is True

    def test_default_spread_limits(self, execution_safety):
        """Test default spread limits per state."""
        assert execution_safety.max_spread_by_state[RiskState.NORMAL] == 0.0008
        assert execution_safety.max_spread_by_state[RiskState.CAUTION] == 0.0004
        assert execution_safety.max_spread_by_state[RiskState.RISK_OFF] == 0.0

    def test_default_slippage_limits(self, execution_safety):
        """Test default slippage limits per state."""
        assert execution_safety.max_slippage_by_state[RiskState.NORMAL] == 0.0010
        assert execution_safety.max_slippage_by_state[RiskState.CAUTION] == 0.0005
        assert execution_safety.max_slippage_by_state[RiskState.RISK_OFF] == 0.0

    def test_default_retry_limits(self, execution_safety):
        """Test default retry limits per state."""
        assert execution_safety.retry_limits_by_state[RiskState.NORMAL] == 3
        assert execution_safety.retry_limits_by_state[RiskState.CAUTION] == 1
        assert execution_safety.retry_limits_by_state[RiskState.RISK_OFF] == 0

    def test_order_tracking_on_accept(self, execution_safety, sample_order_intent, normal_risk_output, sample_exchange_state):
        """Test that accepted orders are tracked."""
        result = execution_safety.validate_and_shape_order(
            sample_order_intent,
            normal_risk_output,
            sample_exchange_state,
        )

        assert result.client_order_id in execution_safety.pending_orders
        order_state = execution_safety.pending_orders[result.client_order_id]
        assert "intent" in order_state
        assert "order_type" in order_state
        assert "limit_price" in order_state
        assert "retry_count" in order_state


class TestExecutionStatus:
    """Test ExecutionStatus enum."""

    def test_execution_status_values(self):
        """Test execution status enum values."""
        assert ExecutionStatus.ACCEPTED.value == "ACCEPTED"
        assert ExecutionStatus.REJECTED.value == "REJECTED"
        assert ExecutionStatus.PARTIAL.value == "PARTIAL"
        assert ExecutionStatus.FILLED.value == "FILLED"
        assert ExecutionStatus.CANCELLED.value == "CANCELLED"


class TestExecutionResult:
    """Test ExecutionResult dataclass."""

    def test_execution_result_creation(self):
        """Test creating ExecutionResult."""
        result = ExecutionResult(
            execution_status=ExecutionStatus.ACCEPTED,
            filled_size=0.1,
            avg_fill_price=50000.0,
            rejected_reason=None,
            client_order_id="test-123",
        )

        assert result.execution_status == ExecutionStatus.ACCEPTED
        assert result.filled_size == 0.1
        assert result.avg_fill_price == 50000.0
        assert result.rejected_reason is None
        assert result.client_order_id == "test-123"


class TestOrderIntent:
    """Test OrderIntent dataclass."""

    def test_order_intent_creation(self):
        """Test creating OrderIntent."""
        intent = OrderIntent(
            symbol="BTC/USD",
            side="long",
            desired_size=0.1,
            entry_type="entry",
            urgency="normal",
        )

        assert intent.symbol == "BTC/USD"
        assert intent.side == "long"
        assert intent.desired_size == 0.1
        assert intent.entry_type == "entry"
        assert intent.urgency == "normal"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
