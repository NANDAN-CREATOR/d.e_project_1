"""
app/ingestion/fetcher.py
=========================
Market data fetcher using yfinance with synthetic data fallback.

Fetches historical OHLCV data for any ticker.
Falls back to realistic synthetic data when yfinance is unavailable
or returns no data (network issues, invalid ticker, rate limiting).
"""

import uuid
from datetime import datetime, date, timedelta
from typing import Any, Dict, List, Optional

try:
    import yfinance as yf
    YFINANCE_AVAILABLE = True
except ImportError:
    YFINANCE_AVAILABLE = False

from app.utils.logger import get_logger

logger = get_logger(__name__)


def fetch_ohlcv(
    ticker:     str,
    period:     str = "1y",
    interval:   str = "1d",
    start_date: Optional[str] = None,
    end_date:   Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Fetch OHLCV data for a ticker.
    Falls back to synthetic data if yfinance unavailable or returns empty.
    """
    if YFINANCE_AVAILABLE:
        try:
            logger.info(f"Fetching {ticker} from yfinance | period={period}")
            stock = yf.Ticker(ticker)

            if start_date and end_date:
                hist = stock.history(start=start_date, end=end_date, interval=interval)
            else:
                hist = stock.history(period=period, interval=interval)

            if not hist.empty:
                records = []
                for idx, row in hist.iterrows():
                    trade_date = idx.date() if hasattr(idx, 'date') else idx
                    try:
                        records.append({
                            "_raw_id":     str(uuid.uuid4()),
                            "_fetched_at": datetime.utcnow().isoformat(),
                            "ticker":      ticker.upper(),
                            "date":        str(trade_date),
                            "open":        str(round(float(row["Open"]),   4)),
                            "high":        str(round(float(row["High"]),   4)),
                            "low":         str(round(float(row["Low"]),    4)),
                            "close":       str(round(float(row["Close"]),  4)),
                            "volume":      str(int(row["Volume"])),
                            "adj_close":   str(round(float(row["Close"]),  4)),
                            "source":      "yfinance",
                        })
                    except Exception:
                        continue

                if records:
                    logger.info(f"Fetched {len(records)} real records for {ticker}")
                    return records

            logger.warning(f"yfinance returned no data for {ticker} — using synthetic data")

        except Exception as e:
            logger.warning(f"yfinance error for {ticker}: {e} — using synthetic data")

    # Always fall back to synthetic data
    days = _period_to_days(period)
    logger.info(f"Generating {days} synthetic records for {ticker}")
    return _generate_sample_data(ticker, days)


def _period_to_days(period: str) -> int:
    """Convert yfinance period string to approximate trading days."""
    mapping = {
        "1d": 1, "5d": 5, "1mo": 21, "3mo": 63, "6mo": 126,
        "1y": 252, "2y": 504, "5y": 1260, "10y": 2520, "ytd": 180, "max": 2520,
    }
    return mapping.get(period, 252)


def _generate_sample_data(ticker: str, days: int = 252) -> List[Dict[str, Any]]:
    """
    Generate realistic synthetic OHLCV data using a random walk with drift.
    Produces data that passes all Bronze DQ checks and generates
    meaningful Silver indicators and Gold signals.
    """
    import random
    import math

    rng = random.Random(hash(ticker.upper()) % 2**32)

    base_prices = {
        "AAPL": 182.0, "MSFT": 375.0, "GOOGL": 140.0, "AMZN": 175.0,
        "TSLA": 240.0, "META": 490.0,  "NVDA": 620.0,  "NFLX": 450.0,
        "JPM":  195.0, "BAC":  35.0,   "GS":   420.0,  "SPY":  450.0,
        "QQQ":  380.0, "RELIANCE.NS": 2800.0, "TCS.NS": 3500.0,
        "BTC-USD": 45000.0,
    }
    price    = base_prices.get(ticker.upper(), 100.0)
    end_date = date.today()
    records  = []

    # Ensure we get enough records for all indicators (need at least 30)
    target_trading_days = max(days, 60)
    calendar_days_needed = int(target_trading_days * 1.5)

    for i in range(calendar_days_needed, 0, -1):
        trade_date = end_date - timedelta(days=i)
        if trade_date.weekday() >= 5:  # skip weekends
            continue
        if len(records) >= target_trading_days:
            break

        # Geometric Brownian Motion — realistic stock price simulation
        # drift=0.0003/day (~7.5% annual), volatility=0.015/day (~24% annual)
        daily_return = rng.gauss(0.0003, 0.015)
        price        = max(price * (1 + daily_return), 0.01)

        open_p  = round(price * rng.uniform(0.997, 1.003), 4)
        high_p  = round(max(open_p, price) * rng.uniform(1.000, 1.020), 4)
        low_p   = round(min(open_p, price) * rng.uniform(0.980, 1.000), 4)
        close_p = round(price, 4)
        volume  = rng.randint(5_000_000, 80_000_000)

        # Guarantee OHLC consistency
        high_p  = max(open_p, high_p, close_p)
        low_p   = min(open_p, low_p,  close_p)

        records.append({
            "_raw_id":     str(uuid.uuid4()),
            "_fetched_at": datetime.utcnow().isoformat(),
            "ticker":      ticker.upper(),
            "date":        str(trade_date),
            "open":        str(open_p),
            "high":        str(high_p),
            "low":         str(low_p),
            "close":       str(close_p),
            "volume":      str(volume),
            "adj_close":   str(close_p),
            "source":      "synthetic_gbm",
        })

    return records