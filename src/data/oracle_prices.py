"""
Oracle Price Feed - Fetch and validate price data from exchanges.

This module provides price data fetching from various exchanges with
robust data quality validation (NaN, infinity, timestamps).
"""
import ccxt
import pandas as pd
import numpy as np
from typing import Optional, Dict, List
from ..logging_config import get_logger

logger = get_logger("oracle_prices")


class OraclePriceFeed:
    """
    Price feed for fetching OHLCV data from supported exchanges.

    Validates data quality including NaN, infinity, timestamps, and spread anomalies.
    """
    def __init__(
        self,
        exchange: str = "kraken",
        enable_rate_limit: bool = True,
    ):
        """
        Initialize Oracle Price Feed.

        Args:
            exchange: Exchange name (kraken, coinbase, binance)
            enable_rate_limit: Whether to enable exchange rate limiting
        """
        ex = exchange.lower()

        if ex == "kraken":
            self.exchange = ccxt.kraken({"enableRateLimit": enable_rate_limit})
            self.default_symbol = "BTC/USD"
        elif ex == "coinbase":
            self.exchange = ccxt.coinbase({"enableRateLimit": enable_rate_limit})
            self.default_symbol = "BTC/USD"
        elif ex == "binance":
            self.exchange = ccxt.binance({"enableRateLimit": enable_rate_limit})
            self.default_symbol = "BTC/USDT"
        else:
            raise ValueError(f"Unsupported exchange: {exchange}")

        self.exchange_name = exchange

        logger.info(
            "OraclePriceFeed initialized",
            extra={
                "exchange": exchange,
                "default_symbol": self.default_symbol,
                "rate_limit": enable_rate_limit,
            }
        )

    def get_ohlcv(
        self,
        symbol: Optional[str] = None,
        timeframe: str = "15m",
        limit: int = 200,
        validate: bool = True,
    ) -> pd.DataFrame:
        """
        Fetch OHLCV data from exchange.

        Args:
            symbol: Trading symbol (e.g., "BTC/USD", "ETH/USD")
            timeframe: Candle timeframe (1m, 5m, 15m, 1h, 4h, 1d)
            limit: Number of candles to fetch
            validate: Whether to validate data quality

        Returns:
            DataFrame with columns: timestamp, open, high, low, close, volume

        Raises:
            ValueError: If data validation fails
        """
        symbol = symbol or self.default_symbol

        logger.info(
            "Fetching OHLCV data",
            extra={
                "exchange": self.exchange_name,
                "symbol": symbol,
                "timeframe": timeframe,
                "limit": limit,
            }
        )

        try:
            ohlcv = self.exchange.fetch_ohlcv(
                symbol=symbol,
                timeframe=timeframe,
                limit=limit,
            )
        except Exception as e:
            logger.error(
                "Failed to fetch OHLCV data",
                extra={
                    "exchange": self.exchange_name,
                    "symbol": symbol,
                    "error": str(e),
                }
            )
            raise

        df = pd.DataFrame(ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"])
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)

        # Validate data if requested
        if validate:
            validation_result = self.validate_ohlcv(df, symbol)
            if not validation_result["valid"]:
                logger.error(
                    "Data validation failed",
                    extra={
                        "symbol": symbol,
                        "validation_errors": validation_result["errors"],
                    }
                )
                raise ValueError(
                    f"Data validation failed for {symbol}: {validation_result['errors']}"
                )

        logger.info(
            "OHLCV data fetched successfully",
            extra={
                "symbol": symbol,
                "rows": len(df),
                "start_time": df.iloc[0]["timestamp"].isoformat() if len(df) > 0 else None,
                "end_time": df.iloc[-1]["timestamp"].isoformat() if len(df) > 0 else None,
            }
        )

        return df

    def validate_ohlcv(
        self,
        df: pd.DataFrame,
        symbol: str,
    ) -> Dict:
        """
        Validate OHLCV data quality.

        Args:
            df: DataFrame with OHLCV data
            symbol: Trading symbol for error reporting

        Returns:
            Dict with 'valid' (bool) and 'errors' (list of strings)
        """
        errors = []

        if df.empty:
            errors.append("Empty DataFrame")
            return {"valid": False, "errors": errors}

        # Check for required columns
        required_columns = ["timestamp", "open", "high", "low", "close", "volume"]
        missing_columns = [col for col in required_columns if col not in df.columns]
        if missing_columns:
            errors.append(f"Missing columns: {missing_columns}")
            return {"valid": False, "errors": errors}

        # Check for NaN values
        nan_counts = df[required_columns].isna().sum()
        if nan_counts.any():
            nan_cols = nan_counts[nan_counts > 0].index.tolist()
            errors.append(f"NaN values found in columns: {nan_cols}")
            logger.warning(
                "NaN values detected",
                extra={"symbol": symbol, "nan_counts": nan_counts.to_dict()}
            )

        # Check for infinity values
        inf_cols = []
        for col in ["open", "high", "low", "close", "volume"]:
            if df[col].dtype in [np.float64, np.float32]:
                if np.isinf(df[col]).any():
                    inf_cols.append(col)

        if inf_cols:
            errors.append(f"Infinity values found in columns: {inf_cols}")
            logger.warning(
                "Infinity values detected",
                extra={"symbol": symbol, "inf_columns": inf_cols}
            )

        # Check for negative or zero prices (invalid)
        price_cols = ["open", "high", "low", "close"]
        for col in price_cols:
            invalid_prices = (df[col] <= 0).sum()
            if invalid_prices > 0:
                errors.append(f"Invalid (<=0) prices in {col}: {invalid_prices} rows")

        # Check volume
        invalid_volume = (df["volume"] < 0).sum()
        if invalid_volume > 0:
            errors.append(f"Negative volume: {invalid_volume} rows")

        # Validate high >= low
        invalid_hl = (df["high"] < df["low"]).sum()
        if invalid_hl > 0:
            errors.append(f"High < Low in {invalid_hl} rows")

        # Validate high/low relative to open/close
        # High should be >= open and close
        invalid_high = ((df["high"] < df["open"]) | (df["high"] < df["close"])).sum()
        if invalid_high > 0:
            errors.append(f"High < open or close in {invalid_high} rows")

        # Low should be <= open and close
        invalid_low = ((df["low"] > df["open"]) | (df["low"] > df["close"])).sum()
        if invalid_low > 0:
            errors.append(f"Low > open or close in {invalid_low} rows")

        # Check timestamp monotonicity
        if not df["timestamp"].is_monotonic_increasing:
            errors.append("Timestamps are not monotonically increasing")
            # Try to fix by sorting (modifies df in place)
            df.sort_values("timestamp", inplace=True)
            df.reset_index(drop=True, inplace=True)
            logger.warning(
                "Timestamps were not monotonic, sorted DataFrame",
                extra={"symbol": symbol}
            )

        # Check for gaps in timestamps
        if len(df) > 1:
            time_diffs = df["timestamp"].diff().dropna()
            # Expected time diff should be roughly consistent
            median_diff = time_diffs.median()
            # Allow some tolerance for network delays (within 50% of median)
            large_gaps = time_diffs[time_diffs > median_diff * 1.5]
            if len(large_gaps) > len(df) * 0.1:  # More than 10% gaps
                errors.append(
                    f"Excessive timestamp gaps: {len(large_gaps)} out of {len(df)}"
                )

        # Validate against common sense limits
        # Prices shouldn't change by more than 100% in a single candle (unless it's a very volatile asset)
        price_changes = df["close"].pct_change().abs()
        extreme_changes = price_changes[price_changes > 1.0]  # > 100%
        if len(extreme_changes) > 0:
            errors.append(
                f"Extreme price changes (>100%) in {len(extreme_changes)} candles"
            )
            logger.warning(
                "Extreme price changes detected",
                extra={
                    "symbol": symbol,
                    "count": len(extreme_changes),
                    "max_change": extreme_changes.max(),
                }
            )

        is_valid = len(errors) == 0

        if is_valid:
            logger.debug("Data validation passed", extra={"symbol": symbol, "rows": len(df)})
        else:
            logger.warning(
                "Data validation found issues",
                extra={"symbol": symbol, "errors": errors}
            )

        return {"valid": is_valid, "errors": errors}

    def get_ticker(
        self,
        symbol: Optional[str] = None,
        validate: bool = True,
    ) -> Dict:
        """
        Fetch current ticker data.

        Args:
            symbol: Trading symbol
            validate: Whether to validate data quality

        Returns:
            Dict with ticker information including bid, ask, last price
        """
        symbol = symbol or self.default_symbol

        logger.debug(
            "Fetching ticker data",
            extra={
                "exchange": self.exchange_name,
                "symbol": symbol,
            }
        )

        try:
            ticker = self.exchange.fetch_ticker(symbol)
        except Exception as e:
            logger.error(
                "Failed to fetch ticker data",
                extra={
                    "exchange": self.exchange_name,
                    "symbol": symbol,
                    "error": str(e),
                }
            )
            raise

        # Validate ticker data if requested
        if validate:
            validation_result = self.validate_ticker(ticker, symbol)
            if not validation_result["valid"]:
                logger.error(
                    "Ticker validation failed",
                    extra={
                        "symbol": symbol,
                        "validation_errors": validation_result["errors"],
                    }
                )
                raise ValueError(
                    f"Ticker validation failed for {symbol}: {validation_result['errors']}"
                )

        return ticker

    def validate_ticker(
        self,
        ticker: Dict,
        symbol: str,
    ) -> Dict:
        """
        Validate ticker data quality.

        Args:
            ticker: Ticker dict from exchange
            symbol: Trading symbol for error reporting

        Returns:
            Dict with 'valid' (bool) and 'errors' (list of strings)
        """
        errors = []

        # Check for required fields
        required_fields = ["bid", "ask", "last"]
        for field in required_fields:
            if field not in ticker:
                errors.append(f"Missing required field: {field}")
                continue

            value = ticker[field]

            # Check for NaN or infinity
            if value is None or not np.isfinite(value):
                errors.append(f"Invalid {field}: {value}")
                continue

            # Check for negative or zero prices
            if value <= 0:
                errors.append(f"Invalid {field} (<=0): {value}")

        # Check spread (bid should be less than ask)
        if "bid" in ticker and "ask" in ticker:
            bid = ticker["bid"]
            ask = ticker["ask"]

            if bid is not None and ask is not None:
                if bid >= ask:
                    errors.append(f"Invalid spread: bid ({bid}) >= ask ({ask})")

                # Check for extreme spread (>5%)
                mid = (bid + ask) / 2
                spread_pct = (ask - bid) / mid if mid > 0 else 0
                if spread_pct > 0.05:
                    errors.append(f"Extreme spread: {spread_pct:.2%}")

        is_valid = len(errors) == 0

        if is_valid:
            logger.debug(
                "Ticker validation passed",
                extra={
                    "symbol": symbol,
                    "bid": ticker.get("bid"),
                    "ask": ticker.get("ask"),
                    "last": ticker.get("last"),
                }
            )
        else:
            logger.warning(
                "Ticker validation found issues",
                extra={"symbol": symbol, "errors": errors}
            )

        return {"valid": is_valid, "errors": errors}

    def get_market_data_with_validation(
        self,
        symbol: Optional[str] = None,
        timeframe: str = "15m",
        limit: int = 200,
    ) -> Dict:
        """
        Fetch market data with full validation, returning a structured market data dict.

        Args:
            symbol: Trading symbol
            timeframe: Candle timeframe
            limit: Number of candles

        Returns:
            Dict with OHLCV data and current ticker with bid/ask
        """
        symbol = symbol or self.default_symbol

        # Fetch OHLCV
        df = self.get_ohlcv(symbol=symbol, timeframe=timeframe, limit=limit, validate=True)

        # Fetch ticker
        ticker = self.get_ticker(symbol=symbol, validate=True)

        # Combine into market data dict
        market_data = {
            "symbol": symbol,
            "exchange": self.exchange_name,
            "ohlcv": df,
            "best_bid": ticker.get("bid"),
            "best_ask": ticker.get("ask"),
            "last_price": ticker.get("last"),
        }

        # Add latest candle data for convenience
        if len(df) > 0:
            latest = df.iloc[-1]
            market_data.update({
                "open": latest["open"],
                "high": latest["high"],
                "low": latest["low"],
                "close": latest["close"],
                "volume": latest["volume"],
            })

        logger.info(
            "Market data fetched successfully",
            extra={
                "symbol": symbol,
                "candles": len(df),
                "last_price": ticker.get("last"),
            }
        )

        return market_data


# Convenience function for creating feeds
def create_feed(
    exchange: str = "kraken",
    enable_rate_limit: bool = True,
) -> OraclePriceFeed:
    """
    Create an OraclePriceFeed instance.

    Args:
        exchange: Exchange name
        enable_rate_limit: Whether to enable rate limiting

    Returns:
        OraclePriceFeed instance
    """
    return OraclePriceFeed(exchange=exchange, enable_rate_limit=enable_rate_limit)


if __name__ == "__main__":
    # Test the feed
    import logging

    # Set up logging to see the structured output
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    feed = OraclePriceFeed("kraken")

    # Test OHLCV fetch
    df = feed.get_ohlcv(limit=5)
    print(df)
    print("last close:", df.iloc[-1]["close"])

    # Test ticker fetch
    ticker = feed.get_ticker()
    print("Ticker:", ticker)

    # Test market data fetch
    market_data = feed.get_market_data_with_validation()
    print("Market data keys:", market_data.keys())
