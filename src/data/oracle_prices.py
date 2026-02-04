import ccxt
import pandas as pd

class OraclePriceFeed:
    def __init__(self, exchange: str = "kraken"):
        ex = exchange.lower()
        if ex == "kraken":
            self.exchange = ccxt.kraken({"enableRateLimit": True})
            self.default_symbol = "BTC/USD"
        elif ex == "coinbase":
            self.exchange = ccxt.coinbase({"enableRateLimit": True})
            self.default_symbol = "BTC/USD"
        elif ex == "binance":
            # si algún día vuelve a funcionar
            self.exchange = ccxt.binance({"enableRateLimit": True})
            self.default_symbol = "BTC/USDT"
        else:
            raise ValueError("Unsupported exchange")

    def get_ohlcv(
        self,
        symbol: str | None = None,
        timeframe: str = "15m",
        limit: int = 200,
    ) -> pd.DataFrame:
        symbol = symbol or self.default_symbol
        ohlcv = self.exchange.fetch_ohlcv(symbol=symbol, timeframe=timeframe, limit=limit)
        df = pd.DataFrame(ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"])
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
        return df

if __name__ == "__main__":
    feed = OraclePriceFeed("kraken")
    df = feed.get_ohlcv(limit=5)
    print(df)
    print("last close:", df.iloc[-1]["close"])
