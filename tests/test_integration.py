"""
Integration tests for Phase 1 skills.

Tests the integration of Market Risk Sentinel and Execution Safety
with the existing codebase (ab_backtest.py and paper.py).
"""
import pytest
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.ab_backtest import main as ab_backtest_main
from src.execution.paper import PaperExecutor


class TestMarketRiskSentinelIntegration:
    """Test Market Risk Sentinel integration with ab_backtest.py."""

    def test_ab_backtest_uses_market_risk_sentinel(self):
        """
        Test that ab_backtest.py imports and uses Market Risk Sentinel.
        """
        # Check that the module imports successfully
        try:
            import src.ab_backtest as ab_module
            from src.market_risk_sentinel import MarketRiskSentinel

            # Check that MarketRiskSentinel is imported
            assert hasattr(ab_module, 'MarketRiskSentinel')

            # Check that it's used in main function
            import inspect
            source = inspect.getsource(ab_module.main)
            assert 'sentinel' in source
            assert 'MarketRiskSentinel' in source
            assert 'risk_output' in source
            assert 'trade_allowed' in source

        except ImportError as e:
            pytest.fail(f"Failed to import ab_backtest: {e}")

    def test_ab_backtest_checks_risk_before_trading(self):
        """
        Test that ab_backtest.py checks trade_allowed before executing trades.
        """
        import src.ab_backtest as ab_module
        import inspect

        source = inspect.getsource(ab_module.main)

        # Verify risk check happens before trade execution
        assert 'risk_output.trade_allowed' in source
        assert 'if not risk_output.trade_allowed' in source
        assert 'blocked_by_risk' in source


class TestExecutionSafetyIntegration:
    """Test Execution Safety integration with paper.py."""

    def test_paper_uses_execution_safety(self):
        """
        Test that paper.py imports and uses Execution Safety.
        """
        try:
            from src.execution.paper import PaperExecutor
            from src.execution_safety import ExecutionSafety

            # Create a PaperExecutor instance
            executor = PaperExecutor(starting_balance=1000.0)

            # Check that ExecutionSafety is initialized
            assert hasattr(executor, 'execution_safety')
            assert isinstance(executor.execution_safety, ExecutionSafety)

        except ImportError as e:
            pytest.fail(f"Failed to import paper executor: {e}")

    def test_paper_validates_orders_before_execution(self):
        """
        Test that paper.py validates orders before placing/closing trades.
        """
        from src.execution.paper import PaperExecutor
        import inspect

        source = inspect.getsource(PaperExecutor.place_trade)

        # Verify order validation happens
        assert 'validate_order' in source
        assert 'order_intent' in source
        assert 'execution_result' in source
        assert 'ExecutionStatus.ACCEPTED' in source

        # Check for rejected handling
        assert 'rejected_reason' in source

    def test_paper_executor_thread_safety(self):
        """
        Test that PaperExecutor uses locks for thread safety.
        """
        from src.execution.paper import PaperExecutor
        import inspect

        source = inspect.getsource(PaperExecutor)

        # Check for thread safety
        assert 'threading.Lock' in source or 'thread lock' in source.lower()
        assert 'with self._lock' in source


class TestEndToEndFlow:
    """Test end-to-end flow with integrated skills."""

    def test_paper_executor_with_execution_safety(self):
        """
        Test that PaperExecutor can place and close trades with Execution Safety.
        """
        from src.execution.paper import PaperExecutor

        executor = PaperExecutor(starting_balance=1000.0)

        # Place a trade
        trade = executor.place_trade(
            market_id=1,
            side="YES",
            price=0.5,
            size=10.0,
            urgency="normal"
        )

        assert trade.status == "OPEN"
        assert trade.side == "YES"
        assert trade.size == 10.0
        assert executor.balance < 1000.0  # Balance decreased

        # Close the trade
        closed_trade = executor.close_trade(
            trade_id=trade.trade_id,
            price=0.55,
            urgency="normal"
        )

        assert closed_trade.status == "CLOSED"
        assert closed_trade.exit_price == 0.55

    def test_paper_executor_handles_rejected_orders(self):
        """
        Test that PaperExecutor raises ValueError when order is rejected.
        """
        from src.execution.paper import PaperExecutor
        from src.execution_safety import ExecutionSafety

        # Create executor with strict Execution Safety
        executor = PaperExecutor(starting_balance=1000.0)

        # Manually set execution safety to reject all orders
        original_validate = executor.execution_safety.validate_order

        def reject_all(*args, **kwargs):
            from src.execution_safety import ExecutionResult, ExecutionStatus
            return ExecutionResult(
                execution_status=ExecutionStatus.REJECTED,
                filled_size=0.0,
                avg_fill_price=0.0,
                rejected_reason="TEST_REJECT",
                client_order_id="test_id"
            )

        executor.execution_safety.validate_order = reject_all

        # Try to place a trade - should be rejected
        with pytest.raises(ValueError, match="Order rejected"):
            executor.place_trade(
                market_id=1,
                side="YES",
                price=0.5,
                size=10.0
            )

        # Restore original
        executor.execution_safety.validate_order = original_validate

    def test_paper_executor_summary_includes_execution_safety_context(self):
        """
        Test that summary method works correctly with Execution Safety integration.
        """
        from src.execution.paper import PaperExecutor

        executor = PaperExecutor(starting_balance=1000.0)

        # Place and close a trade
        trade = executor.place_trade(
            market_id=1,
            side="YES",
            price=0.5,
            size=10.0
        )

        executor.close_trade(
            trade_id=trade.trade_id,
            price=0.55
        )

        # Get summary
        summary = executor.summary()

        assert "balance" in summary
        assert "num_trades" in summary
        assert summary["num_trades"] == 1
        assert summary["balance"] < 1000.0  # Account for PnL


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
