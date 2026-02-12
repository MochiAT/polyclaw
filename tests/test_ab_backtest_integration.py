"""
Integration tests for Portfolio Guardrails with ab_backtest.
"""
import pytest
from src.ab_backtest import (
    Stats,
    BaselineDirection,
    RSIReversionSignal,
    outcome_up,
    payout_for_side,
)
from src.portfolio_guardrails import (
    PortfolioGuardrails,
    PortfolioState,
    PortfolioLimits,
)
from src.market_risk_sentinel import MarketRiskSentinel


@pytest.fixture
def guardrails():
    """Create a test guardrails instance."""
    return PortfolioGuardrails()


@pytest.fixture
def sentinel():
    """Create a test sentinel instance."""
    return MarketRiskSentinel(asset="BTC", window_days=1, hysteresis_checks=1)


class TestBacktestPortfolioGuardrailsIntegration:
    """Integration tests for backtest with portfolio guardrails."""

    def test_stats_initialization_with_portfolio_blocking(self):
        """Test Stats initialization includes portfolio blocking counter."""
        stats = Stats()

        assert stats.blocked_by_portfolio == 0

    def test_drawdown_prevents_trading_integration(self, guardrails):
        """Test that severe drawdown prevents trading in backtest context."""
        stats = Stats()
        stats.balance = 9000.0  # 10% drawdown from peak
        stats.equity_peak = 10000.0

        # Check drawdown
        state = guardrails.check_drawdown(stats.balance, stats.equity_peak)

        # Should be in STOP_TRADING or worse
        assert state in [PortfolioState.STOP_TRADING, PortfolioState.FREEZE]

        # Trading should be blocked
        assert state != PortfolioState.NORMAL

    def test_position_size_prevents_large_trades(self, guardrails):
        """Test that oversized position is rejected in backtest context."""
        stats = Stats()
        stats.balance = 10000.0

        trade_cost = 2000.0  # 20% of equity > 10% limit

        # Check position size
        is_valid = guardrails.check_position_size(trade_cost, stats.balance)

        assert is_valid is False

    def test_exposure_prevents_overexposure(self, guardrails):
        """Test that excessive total exposure is rejected in backtest context."""
        stats = Stats()
        stats.balance = 10000.0

        current_exposure = 2500.0  # 25% of equity
        new_exposure = 3500.0     # 35% of equity > 30% limit

        # Current exposure should be valid
        assert guardrails.check_exposure(current_exposure, stats.balance) is True

        # New exposure should be invalid
        assert guardrails.check_exposure(new_exposure, stats.balance) is False

    def test_combined_checks_all_pass(self, guardrails):
        """Test that all checks pass for valid trade."""
        stats = Stats()
        stats.balance = 10000.0
        stats.equity_peak = 10000.0

        trade_cost = 500.0  # 5% of equity
        total_exposure = 2000.0  # 20% of equity

        # Check all conditions
        state = guardrails.check_drawdown(stats.balance, stats.equity_peak)
        position_valid = guardrails.check_position_size(trade_cost, stats.balance)
        exposure_valid = guardrails.check_exposure(total_exposure, stats.balance)

        assert state == PortfolioState.NORMAL
        assert position_valid is True
        assert exposure_valid is True

    def test_evaluate_all_with_backtest_scenario(self, guardrails):
        """Test evaluate_all with typical backtest scenario."""
        # Simulate backtest state
        equity = 9800.0
        equity_peak = 10000.0
        position_size = 800.0
        total_exposure = 2500.0

        result = guardrails.evaluate_all(
            equity=equity,
            equity_peak=equity_peak,
            position_size=position_size,
            total_exposure=total_exposure,
        )

        # All checks should pass
        assert result["all_valid"] is True
        assert result["risk_multiplier"] == 1.0

    def test_drawdown_sequence_in_backtest(self, guardrails):
        """Test drawdown progression through states during backtest."""
        stats = Stats()
        stats.balance = 10000.0
        stats.equity_peak = 10000.0

        # Initial state
        state1 = guardrails.check_drawdown(stats.balance, stats.equity_peak)
        assert state1 == PortfolioState.NORMAL

        # Small loss (3% drawdown) - still within < 2x threshold
        stats.balance = 9700.0
        state2 = guardrails.check_drawdown(stats.balance, stats.equity_peak)
        assert state2 == PortfolioState.NORMAL

        # Medium loss (6% drawdown) - >= 3x threshold = STOP_TRADING
        stats.balance = 9400.0
        state3 = guardrails.check_drawdown(stats.balance, stats.equity_peak)
        assert state3 == PortfolioState.STOP_TRADING

        # Large loss (9% drawdown) - >= 4x threshold = FREEZE
        stats.balance = 9100.0
        state4 = guardrails.check_drawdown(stats.balance, stats.equity_peak)
        assert state4 == PortfolioState.FREEZE


class TestStrategyWithGuardrails:
    """Test strategies combined with guardrails."""

    def test_baseline_strategy_normal_conditions(self, guardrails):
        """Test baseline strategy with normal conditions."""
        stats = Stats()
        stats.balance = 10000.0
        stats.equity_peak = 10000.0

        strategy = BaselineDirection()

        # Mock row data
        import pandas as pd
        row = pd.Series({
            "momentum_3": 0.5,
            "close": 1000.0,
            "open": 990.0,
        })

        # Check guardrails first
        state = guardrails.check_drawdown(stats.balance, stats.equity_peak)
        assert state == PortfolioState.NORMAL

        # Strategy should generate signal
        side = strategy.decide(row)
        assert side != "SKIP"

    def test_rsi_strategy_with_reduce_risk(self, guardrails):
        """Test RSI strategy with REDUCE_RISK state."""
        stats = Stats()
        stats.balance = 9500.0
        stats.equity_peak = 10000.0

        strategy = RSIReversionSignal()

        # Mock row data
        import pandas as pd
        row = pd.Series({
            "rsi_14": 25.0,
            "close": 1000.0,
            "open": 990.0,
        })

        # Check guardrails
        state = guardrails.check_drawdown(stats.balance, stats.equity_peak)
        assert state == PortfolioState.REDUCE_RISK

        # Strategy still generates signal, but trading should be cautious
        side = strategy.decide(row)
        assert side == "YES"

        # Risk multiplier should be 0.5
        multiplier = guardrails.get_risk_multiplier()
        assert multiplier == 0.5

    def test_strategy_blocked_in_freeze_state(self, guardrails):
        """Test that strategies are blocked in FREEZE state."""
        stats = Stats()
        stats.balance = 9000.0
        stats.equity_peak = 10000.0

        # Check guardrails - should be FREEZE
        state = guardrails.check_drawdown(stats.balance, stats.equity_peak)
        assert state == PortfolioState.FREEZE

        # Risk multiplier should be 0.0
        multiplier = guardrails.get_risk_multiplier()
        assert multiplier == 0.0


class TestMultipleStrategiesWithGuardrails:
    """Test multiple strategies sharing guardrails."""

    def test_two_strategies_with_shared_guardrails(self, guardrails):
        """Test two strategies sharing same guardrails instance."""
        stats1 = Stats(balance=10000.0, equity_peak=10000.0)
        stats2 = Stats(balance=10000.0, equity_peak=10000.0)

        strategy1 = BaselineDirection()
        strategy2 = RSIReversionSignal()

        # Mock row data
        import pandas as pd
        row = pd.Series({
            "momentum_3": 0.5,
            "rsi_14": 25.0,
            "close": 1000.0,
            "open": 990.0,
        })

        # Both strategies should pass guardrails
        state1 = guardrails.check_drawdown(stats1.balance, stats1.equity_peak)
        state2 = guardrails.check_drawdown(stats2.balance, stats2.equity_peak)

        assert state1 == PortfolioState.NORMAL
        assert state2 == PortfolioState.NORMAL

    def test_one_strategy_blocked_by_drawdown(self, guardrails):
        """Test scenario where one strategy hits drawdown limit."""
        stats1 = Stats(balance=9000.0, equity_peak=10000.0)  # 10% drawdown
        stats2 = Stats(balance=9500.0, equity_peak=10000.0)  # 5% drawdown

        # Check drawdown for both
        state1 = guardrails.check_drawdown(stats1.balance, stats1.equity_peak)
        state2 = guardrails.check_drawdown(stats2.balance, stats2.equity_peak)

        # stats1 should be in worse state than stats2
        assert state1.value >= state2.value

    def test_exposure_check_across_strategies(self, guardrails):
        """Test exposure check considering multiple strategies."""
        equity = 10000.0

        # Simulate exposure from strategy 1
        exposure1 = 1500.0  # 15% < 30% limit
        assert guardrails.check_exposure(exposure1, equity) is True

        # Add exposure from strategy 2 - still within 30% limit
        exposure2 = 2500.0  # 25% < 30% limit
        assert guardrails.check_exposure(exposure2, equity) is True

        # Exceed limit
        exposure3 = 3500.0  # 35% > 30% limit
        assert guardrails.check_exposure(exposure3, equity) is False


class TestGuardrailsWithMarketSentinel:
    """Test guardrails integration with market risk sentinel."""

    def test_both_sentinels_normal_state(self, guardrails, sentinel):
        """Test both sentinels in normal state."""
        # Portfolio guardrails
        stats = Stats(balance=10000.0, equity_peak=10000.0)
        portfolio_state = guardrails.check_drawdown(stats.balance, stats.equity_peak)
        assert portfolio_state == PortfolioState.NORMAL

        # Market sentinel
        market_data = {
            "open": 50000.0,
            "high": 50050.0,
            "low": 49950.0,
            "close": 50000.0,
            "volume": 100.0,
        }
        account_state = {"equity_current": 10000.0, "equity_peak_today": 10000.0}
        risk_output = sentinel.evaluate(market_data, account_state)

        assert risk_output.trade_allowed is True
        assert guardrails.get_risk_multiplier() == 1.0

    def test_portfolio_stop_trading_allows_reduce_only(self, guardrails, sentinel):
        """Test portfolio STOP_TRADING allows reduce-only trades."""
        # Portfolio in STOP_TRADING
        stats = Stats(balance=9400.0, equity_peak=10000.0)  # 6% drawdown
        portfolio_state = guardrails.check_drawdown(stats.balance, stats.equity_peak)
        assert portfolio_state == PortfolioState.STOP_TRADING

        # Market still normal
        market_data = {
            "open": 50000.0,
            "high": 50050.0,
            "low": 49950.0,
            "close": 50000.0,
            "volume": 100.0,
        }
        account_state = {"equity_current": 10000.0, "equity_peak_today": 10000.0}
        risk_output = sentinel.evaluate(market_data, account_state)

        # Portfolio should block entries
        assert guardrails.get_risk_multiplier() == 0.0

    def test_market_sentinel_freeze_overrides_normal_portfolio(self, guardrails, sentinel):
        """Test that market sentinel FREEZE overrides normal portfolio state."""
        # Portfolio normal
        stats = Stats(balance=10000.0, equity_peak=10000.0)
        portfolio_state = guardrails.check_drawdown(stats.balance, stats.equity_peak)
        assert portfolio_state == PortfolioState.NORMAL

        # Market in FREEZE (extreme spread)
        market_data = {
            "open": 50000.0,
            "high": 50100.0,
            "low": 49900.0,
            "close": 50000.0,
            "best_bid": 49000.0,
            "best_ask": 51000.0,  # Extreme spread
        }
        account_state = {"equity_current": 10000.0, "equity_peak_today": 10000.0}
        risk_output = sentinel.evaluate(market_data, account_state)

        # Market sentinel should block trading
        assert risk_output.trade_allowed is False


class TestCustomLimitsIntegration:
    """Test integration with custom portfolio limits."""

    def test_custom_limits_more_permissive(self):
        """Test with more permissive limits."""
        custom_limits = PortfolioLimits(
            max_drawdown_daily=0.05,  # 5%
            max_position_size=0.20,  # 20%
            max_total_exposure=0.50,  # 50%
        )
        guardrails = PortfolioGuardrails(limits=custom_limits)

        stats = Stats(balance=9200.0, equity_peak=10000.0)  # 8% drawdown

        # With default limits, 8% would be FREEZE
        # With 5% limit, 8% is 1.6x = still NORMAL (< 2x threshold)
        state = guardrails.check_drawdown(stats.balance, stats.equity_peak)
        assert state == PortfolioState.NORMAL

    def test_custom_limits_stricter(self):
        """Test with stricter limits."""
        custom_limits = PortfolioLimits(
            max_drawdown_daily=0.01,  # 1%
            max_position_size=0.05,  # 5%
            max_total_exposure=0.15,  # 15%
        )
        guardrails = PortfolioGuardrails(limits=custom_limits)

        stats = Stats(balance=9800.0, equity_peak=10000.0)  # 2% drawdown

        # With 1% limit, 2% is 2x = REDUCE_RISK
        state = guardrails.check_drawdown(stats.balance, stats.equity_peak)
        assert state == PortfolioState.REDUCE_RISK

        # Position check with stricter limit
        position_valid = guardrails.check_position_size(600.0, stats.balance)  # ~6%
        assert position_valid is False


class TestStatsWithPnLTracking:
    """Test Stats class with PnL tracking and guardrails."""

    def test_stats_apply_pnl_updates_peak(self):
        """Test that PnL application updates equity peak."""
        stats = Stats()

        # Apply profit
        stats.apply_pnl(100.0)
        assert stats.balance == 1100.0
        assert stats.equity_peak == 1100.0

        # Apply another profit
        stats.apply_pnl(50.0)
        assert stats.balance == 1150.0
        assert stats.equity_peak == 1150.0

    def test_stats_apply_pnl_updates_drawdown(self):
        """Test that PnL application tracks drawdown correctly."""
        stats = Stats()

        # Peak at 1200
        stats.apply_pnl(200.0)
        assert stats.equity_peak == 1200.0

        # Loss to 1100
        stats.apply_pnl(-100.0)
        expected_dd = (1200.0 - 1100.0) / 1200.0
        assert abs(stats.max_drawdown - expected_dd) < 0.0001

    def test_stats_blocked_counters(self):
        """Test that blocked counters increment correctly."""
        stats = Stats()

        stats.blocked_by_risk += 5
        stats.blocked_by_portfolio += 3

        assert stats.blocked_by_risk == 5
        assert stats.blocked_by_portfolio == 3


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
