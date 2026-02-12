"""
Unit tests for Oracle Price Feed.
"""
import pytest
import pandas as pd
import numpy as np
from src.data.oracle_prices import (
    OraclePriceFeed,
)


@pytest.fixture
def price_feed():
    """Create an OraclePriceFeed instance for testing."""
    return OraclePriceFeed(exchange="kraken")


@pytest.fixture
def valid_ohlcv_df():
    """Create a valid OHLCV DataFrame."""
    data = [
        [1000000, 50000.0, 50100.0, 49900.0, 50050.0, 100.0],
        [1060000, 50050.0, 50150.0, 49950.0, 50100.0, 110.0],
        [1120000, 50100.0, 50200.0, 50000.0, 50150.0, 120.0],
    ]
    df = pd.DataFrame(data, columns=["timestamp", "open", "high", "low", "close", "volume"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    return df


@pytest.fixture
def invalid_ohlcv_with_nan():
    """Create an OHLCV DataFrame with NaN values."""
    data = [
        [1000000, 50000.0, 50100.0, 49900.0, 50050.0, 100.0],
        [1060000, np.nan, 50150.0, 49950.0, 50100.0, 110.0],  # NaN open
        [1120000, 50100.0, 50200.0, 50000.0, 50150.0, 120.0],
    ]
    df = pd.DataFrame(data, columns=["timestamp", "open", "high", "low", "close", "volume"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    return df


@pytest.fixture
def invalid_ohlcv_with_infinity():
    """Create an OHLCV DataFrame with infinity values."""
    data = [
        [1000000, 50000.0, 50100.0, 49900.0, 50050.0, 100.0],
        [1060000, 50050.0, np.inf, 49950.0, 50100.0, 110.0],  # Infinity high
        [1120000, 50100.0, 50200.0, 50000.0, 50150.0, 120.0],
    ]
    df = pd.DataFrame(data, columns=["timestamp", "open", "high", "low", "close", "volume"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    return df


@pytest.fixture
def invalid_ohlcv_with_invalid_high_low():
    """Create an OHLCV DataFrame with invalid high/low relationship."""
    data = [
        [1000000, 50000.0, 50100.0, 49900.0, 50050.0, 100.0],
        [1060000, 50050.0, 49950.0, 50050.0, 50100.0, 110.0],  # high < low
        [1120000, 50100.0, 50200.0, 50000.0, 50150.0, 120.0],
    ]
    df = pd.DataFrame(data, columns=["timestamp", "open", "high", "low", "close", "volume"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    return df


@pytest.fixture
def valid_ticker():
    """Create a valid ticker dict."""
    return {
        "bid": 50045.0,
        "ask": 50055.0,
        "last": 50050.0,
        "volume": 1000.0,
    }


@pytest.fixture
def invalid_ticker_bid_ge_ask():
    """Create an invalid ticker with bid >= ask."""
    return {
        "bid": 50060.0,
        "ask": 50055.0,
        "last": 50050.0,
    }


@pytest.fixture
def invalid_ticker_with_nan():
    """Create an invalid ticker with NaN values."""
    return {
        "bid": np.nan,
        "ask": 50055.0,
        "last": 50050.0,
    }


class TestOraclePriceFeed:
    """Test cases for OraclePriceFeed."""

    def test_initialization(self, price_feed):
        """Test price feed initialization."""
        assert price_feed.exchange_name == "kraken"
        assert price_feed.default_symbol == "BTC/USD"

    def test_initialization_unsupported_exchange(self):
        """Test initialization with unsupported exchange."""
        with pytest.raises(ValueError, match="Unsupported exchange"):
            OraclePriceFeed(exchange="unsupported")

    def test_validate_ohlcv_valid(self, price_feed, valid_ohlcv_df):
        """Test OHLCV validation with valid data."""
        result = price_feed.validate_ohlcv(valid_ohlcv_df, "BTC/USD")

        assert result["valid"] is True
        assert len(result["errors"]) == 0

    def test_validate_ohlcv_empty(self, price_feed):
        """Test OHLCV validation with empty DataFrame."""
        empty_df = pd.DataFrame()
        result = price_feed.validate_ohlcv(empty_df, "BTC/USD")

        assert result["valid"] is False
        assert "Empty DataFrame" in result["errors"]

    def test_validate_ohlcv_missing_columns(self, price_feed):
        """Test OHLCV validation with missing columns."""
        df = pd.DataFrame({"timestamp": [1000000], "open": [50000.0]})
        result = price_feed.validate_ohlcv(df, "BTC/USD")

        assert result["valid"] is False
        assert any("Missing columns" in err for err in result["errors"])

    def test_validate_ohlcv_with_nan(self, price_feed, invalid_ohlcv_with_nan):
        """Test OHLCV validation with NaN values."""
        result = price_feed.validate_ohlcv(invalid_ohlcv_with_nan, "BTC/USD")

        assert result["valid"] is False
        assert any("NaN" in err for err in result["errors"])

    def test_validate_ohlcv_with_infinity(self, price_feed, invalid_ohlcv_with_infinity):
        """Test OHLCV validation with infinity values."""
        result = price_feed.validate_ohlcv(invalid_ohlcv_with_infinity, "BTC/USD")

        assert result["valid"] is False
        assert any("Infinity" in err for err in result["errors"])

    def test_validate_ohlcv_invalid_high_low(self, price_feed, invalid_ohlcv_with_invalid_high_low):
        """Test OHLCV validation with invalid high/low relationship."""
        result = price_feed.validate_ohlcv(invalid_ohlcv_with_invalid_high_low, "BTC/USD")

        assert result["valid"] is False
        assert any("High < Low" in err for err in result["errors"])

    def test_validate_ohlcv_non_monotonic_timestamps(self, price_feed):
        """Test OHLCV validation with non-monotonic timestamps."""
        data = [
            [1120000, 50000.0, 50100.0, 49900.0, 50050.0, 100.0],
            [1060000, 50050.0, 50150.0, 49950.0, 50100.0, 110.0],  # Out of order
            [1180000, 50100.0, 50200.0, 50000.0, 50150.0, 120.0],
        ]
        df = pd.DataFrame(data, columns=["timestamp", "open", "high", "low", "close", "volume"])
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)

        result = price_feed.validate_ohlcv(df, "BTC/USD")

        # Validation should detect the issue but sort the data
        assert "Timestamps are not monotonically increasing" in result["errors"]
        # DataFrame should be sorted now
        assert df["timestamp"].is_monotonic_increasing

    def test_validate_ticker_valid(self, price_feed, valid_ticker):
        """Test ticker validation with valid data."""
        result = price_feed.validate_ticker(valid_ticker, "BTC/USD")

        assert result["valid"] is True
        assert len(result["errors"]) == 0

    def test_validate_ticker_missing_fields(self, price_feed):
        """Test ticker validation with missing fields."""
        ticker = {"bid": 50045.0}
        result = price_feed.validate_ticker(ticker, "BTC/USD")

        assert result["valid"] is False
        assert "Missing required field" in result["errors"][0]

    def test_validate_ticker_bid_ge_ask(self, price_feed, invalid_ticker_bid_ge_ask):
        """Test ticker validation with bid >= ask."""
        result = price_feed.validate_ticker(invalid_ticker_bid_ge_ask, "BTC/USD")

        assert result["valid"] is False
        assert "Invalid spread" in result["errors"][0]

    def test_validate_ticker_with_nan(self, price_feed, invalid_ticker_with_nan):
        """Test ticker validation with NaN values."""
        result = price_feed.validate_ticker(invalid_ticker_with_nan, "BTC/USD")

        assert result["valid"] is False
        assert any("Invalid" in err for err in result["errors"])

    def test_validate_ticker_extreme_spread(self, price_feed):
        """Test ticker validation with extreme spread."""
        ticker = {
            "bid": 47500.0,
            "ask": 52500.0,  # 10% spread
            "last": 50000.0,
        }
        result = price_feed.validate_ticker(ticker, "BTC/USD")

        assert result["valid"] is False
        assert "Extreme spread" in result["errors"][0]

    def test_validate_ticker_negative_price(self, price_feed):
        """Test ticker validation with negative price."""
        ticker = {
            "bid": -500.0,
            "ask": 50055.0,
            "last": 50050.0,
        }
        result = price_feed.validate_ticker(ticker, "BTC/USD")

        assert result["valid"] is False
        assert any("Invalid bid" in err for err in result["errors"])

    def test_validate_ticker_zero_price(self, price_feed):
        """Test ticker validation with zero price."""
        ticker = {
            "bid": 0.0,
            "ask": 50055.0,
            "last": 50050.0,
        }
        result = price_feed.validate_ticker(ticker, "BTC/USD")

        assert result["valid"] is False
        assert any("Invalid bid" in err for err in result["errors"])


class TestUtilityFunctions:
    """Test utility functions."""

    def test_create_feed(self):
        """Test create_feed utility function."""
        from src.data.oracle_prices import create_feed

        feed = create_feed(exchange="kraken")
        assert isinstance(feed, OraclePriceFeed)
        assert feed.exchange_name == "kraken"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
