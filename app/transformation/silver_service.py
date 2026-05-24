"""
app/transformation/silver_service.py
======================================
Silver Layer — technical indicator calculation engine.

Indicators calculated:
  Returns:        daily_return_pct, price_range, price_range_pct, vwap
  Moving Avg:     sma_5, sma_20, ema_12, ema_26
  Momentum:       rsi_14
  MACD:           macd, macd_signal, macd_histogram
  Bollinger:      bb_upper, bb_lower, bb_middle
  Volume:         volume_sma_20, volume_ratio
  Trend:          is_bullish, trend (UPTREND/DOWNTREND/SIDEWAYS)

All indicators are calculated using pure Python/math —
no pandas-ta or TA-Lib dependency required.
This makes the project deployable anywhere.
"""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.utils.logger import get_logger

logger = get_logger(__name__)


# ── Indicator calculation helpers ─────────────────────────────────────────────

def _sma(values: List[float], period: int) -> List[Optional[float]]:
    """Simple Moving Average."""
    result = [None] * len(values)
    for i in range(period - 1, len(values)):
        result[i] = round(sum(values[i - period + 1:i + 1]) / period, 4)
    return result


def _ema(values: List[float], period: int) -> List[Optional[float]]:
    """Exponential Moving Average."""
    result = [None] * len(values)
    k = 2 / (period + 1)
    # Seed EMA with SMA of first period
    if len(values) < period:
        return result
    seed = sum(values[:period]) / period
    result[period - 1] = round(seed, 4)
    for i in range(period, len(values)):
        result[i] = round(values[i] * k + result[i - 1] * (1 - k), 4)
    return result


def _rsi(closes: List[float], period: int = 14) -> List[Optional[float]]:
    """Relative Strength Index (Wilder's smoothing method)."""
    result = [None] * len(closes)
    if len(closes) < period + 1:
        return result

    gains, losses = [], []
    for i in range(1, len(closes)):
        change = closes[i] - closes[i - 1]
        gains.append(max(change, 0))
        losses.append(max(-change, 0))

    # First RSI value uses simple average
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    for i in range(period, len(closes)):
        idx = i - period
        if idx > 0:
            avg_gain = (avg_gain * (period - 1) + gains[idx - 1 + period]) / period
            avg_loss = (avg_loss * (period - 1) + losses[idx - 1 + period]) / period

        if avg_loss == 0:
            result[i] = 100.0
        else:
            rs = avg_gain / avg_loss
            result[i] = round(100 - (100 / (1 + rs)), 2)

    return result


def _bollinger_bands(
    closes: List[float], period: int = 20, std_dev: float = 2.0
) -> tuple:
    """Bollinger Bands — upper, middle, lower."""
    upper  = [None] * len(closes)
    middle = [None] * len(closes)
    lower  = [None] * len(closes)

    for i in range(period - 1, len(closes)):
        window = closes[i - period + 1:i + 1]
        avg    = sum(window) / period
        var    = sum((x - avg) ** 2 for x in window) / period
        std    = var ** 0.5
        middle[i] = round(avg, 4)
        upper[i]  = round(avg + std_dev * std, 4)
        lower[i]  = round(avg - std_dev * std, 4)

    return upper, middle, lower


def _classify_trend(
    close: float,
    sma_5: Optional[float],
    sma_20: Optional[float]
) -> Optional[str]:
    """Classify trend based on price vs moving averages."""
    if sma_5 is None or sma_20 is None:
        return None
    if close > sma_5 > sma_20:
        return "UPTREND"
    elif close < sma_5 < sma_20:
        return "DOWNTREND"
    else:
        return "SIDEWAYS"


# ── Main Silver transformation ────────────────────────────────────────────────

def transform_bronze_to_silver(
    bronze_records: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """
    Transform Bronze OHLCV records into Silver with all technical indicators.

    Important: indicators require a minimum window of historical data.
    Records at the start of the series will have None for window-based indicators.
    This is expected behaviour — same as pandas/TA-Lib rolling window calculations.
    """
    valid_recs = [r for r in bronze_records if r.get("is_valid")]
    if not valid_recs:
        return []

    # Sort by date ascending — required for correct indicator calculation
    valid_recs = sorted(valid_recs, key=lambda x: str(x.get("date", "")))

    # Extract price series
    closes  = [r["close"]  for r in valid_recs]
    opens   = [r["open"]   for r in valid_recs]
    highs   = [r["high"]   for r in valid_recs]
    lows    = [r["low"]    for r in valid_recs]
    volumes = [r["volume"] for r in valid_recs]

    # ── Calculate all indicators ──────────────────────────────────────────────
    sma_5_vals   = _sma(closes, 5)
    sma_20_vals  = _sma(closes, 20)
    ema_12_vals  = _ema(closes, 12)
    ema_26_vals  = _ema(closes, 26)
    rsi_14_vals  = _rsi(closes, 14)
    bb_upper, bb_mid, bb_lower = _bollinger_bands(closes, 20)
    vol_sma_20   = _sma(volumes, 20)

    # MACD = EMA12 - EMA26
    macd_line = [
        round(e12 - e26, 4) if e12 and e26 else None
        for e12, e26 in zip(ema_12_vals, ema_26_vals)
    ]
    # MACD Signal = 9-day EMA of MACD line
    macd_values_clean = [v if v is not None else 0.0 for v in macd_line]
    macd_signal_vals  = _ema(macd_values_clean, 9)
    macd_signal_vals  = [
        v if macd_line[i] is not None else None
        for i, v in enumerate(macd_signal_vals)
    ]

    now     = datetime.utcnow()
    results = []

    for i, rec in enumerate(valid_recs):
        close  = closes[i]
        open_p = opens[i]
        high_p = highs[i]
        low_p  = lows[i]
        vol    = volumes[i]

        # Daily return
        prev_close        = closes[i - 1] if i > 0 else None
        daily_return_pct  = round((close - prev_close) / prev_close * 100, 4) \
                            if prev_close else None

        # VWAP estimate
        vwap = round((high_p + low_p + close) / 3, 4)

        # Price range
        price_range     = round(high_p - low_p, 4)
        price_range_pct = round((high_p - low_p) / open_p * 100, 4) if open_p else None

        # Volume ratio
        vol_ratio = round(vol / vol_sma_20[i], 2) if vol_sma_20[i] else None

        # MACD histogram
        ml = macd_line[i]
        ms = macd_signal_vals[i]
        macd_hist = round(ml - ms, 4) if ml is not None and ms is not None else None

        # Trend
        trend = _classify_trend(close, sma_5_vals[i], sma_20_vals[i])

        results.append({
            "record_id":         str(uuid.uuid4()),
            "ticker":            rec["ticker"],
            "date":              rec["date"],
            "open":              open_p,
            "high":              high_p,
            "low":               low_p,
            "close":             close,
            "volume":            vol,
            # Returns
            "daily_return_pct":  daily_return_pct,
            "price_range":       price_range,
            "price_range_pct":   price_range_pct,
            "vwap":              vwap,
            # Moving averages
            "sma_5":             sma_5_vals[i],
            "sma_20":            sma_20_vals[i],
            "ema_12":            ema_12_vals[i],
            "ema_26":            ema_26_vals[i],
            # Momentum
            "rsi_14":            rsi_14_vals[i],
            # MACD
            "macd":              macd_line[i],
            "macd_signal":       macd_signal_vals[i],
            "macd_histogram":    macd_hist,
            # Bollinger Bands
            "bb_upper":          bb_upper[i],
            "bb_lower":          bb_lower[i],
            "bb_middle":         bb_mid[i],
            # Volume
            "volume_sma_20":     vol_sma_20[i],
            "volume_ratio":      vol_ratio,
            # Derived
            "is_bullish":        close > open_p,
            "trend":             trend,
            # Metadata
            "enriched_at":       now,
            "source_record_id":  rec["record_id"],
        })

    return results


# ── DQ Checks ─────────────────────────────────────────────────────────────────

def run_silver_dq_checks(records: List[Dict[str, Any]], ticker: str) -> List[Dict[str, Any]]:
    if not records:
        return []

    total     = len(records)
    now       = datetime.utcnow()
    has_rsi   = sum(1 for r in records if r.get("rsi_14") is not None)
    has_macd  = sum(1 for r in records if r.get("macd")  is not None)
    has_bb    = sum(1 for r in records if r.get("bb_upper") is not None)
    rsi_vals  = [r["rsi_14"] for r in records if r.get("rsi_14") is not None]
    bad_rsi   = sum(1 for v in rsi_vals if not (0 <= v <= 100))

    return [
        {
            "check_name":   "rsi_coverage",
            "ticker":       ticker,
            "layer":        "silver",
            "passed":       has_rsi / total >= 0.90,
            "actual_value": round(has_rsi / total, 4),
            "threshold":    0.90,
            "description":  "RSI must be calculable for 90%+ of records (needs 14 prior days)",
            "checked_at":   now,
        },
        {
            "check_name":   "rsi_validity",
            "ticker":       ticker,
            "layer":        "silver",
            "passed":       bad_rsi == 0,
            "actual_value": float(bad_rsi),
            "threshold":    0.0,
            "description":  "All RSI values must be between 0 and 100",
            "checked_at":   now,
        },
        {
            "check_name":   "macd_coverage",
            "ticker":       ticker,
            "layer":        "silver",
            "passed":       has_macd / total >= 0.80,
            "actual_value": round(has_macd / total, 4),
            "threshold":    0.80,
            "description":  "MACD must be calculable for 80%+ of records (needs 26 prior days)",
            "checked_at":   now,
        },
        {
            "check_name":   "bollinger_coverage",
            "ticker":       ticker,
            "layer":        "silver",
            "passed":       has_bb / total >= 0.85,
            "actual_value": round(has_bb / total, 4),
            "threshold":    0.85,
            "description":  "Bollinger Bands must be calculable for 85%+ of records",
            "checked_at":   now,
        },
    ]
