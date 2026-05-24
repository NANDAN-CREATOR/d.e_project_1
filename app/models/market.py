"""
app/models/market.py
=====================
Pydantic models for each pipeline layer.

Raw    → permissive, accepts strings from any source
Bronze → validated, typed, nullable handled
Silver → enriched with technical indicators
Gold   → enriched with trading signals
"""

from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, Field


# ── RAW ───────────────────────────────────────────────────────────────────────

class RawOHLCV(BaseModel):
    """Raw OHLCV record as received from market data source."""
    ticker:     str
    date:       str
    open:       str
    high:       str
    low:        str
    close:      str
    volume:     str
    source:     Optional[str] = None

    class Config:
        json_schema_extra = {
            "example": {
                "ticker": "AAPL",
                "date":   "2024-01-15",
                "open":   "182.50",
                "high":   "185.20",
                "low":    "181.10",
                "close":  "184.30",
                "volume": "52341200",
                "source": "yfinance",
            }
        }


# ── BRONZE ────────────────────────────────────────────────────────────────────

class BronzeOHLCV(BaseModel):
    """Bronze OHLCV — validated and typed."""
    record_id:    str
    ticker:       str
    date:         Optional[date]
    open:         Optional[float]
    high:         Optional[float]
    low:          Optional[float]
    close:        Optional[float]
    volume:       Optional[int]
    adj_close:    Optional[float]
    source:       Optional[str]
    ingested_at:  datetime
    is_valid:     bool
    error_reason: Optional[str]


# ── SILVER ────────────────────────────────────────────────────────────────────

class SilverOHLCV(BaseModel):
    """
    Silver OHLCV — enriched with technical indicators.

    Indicators calculated:
      daily_return_pct  : (close - prev_close) / prev_close * 100
      price_range       : high - low
      price_range_pct   : (high - low) / open * 100
      vwap              : (high + low + close) / 3
      sma_5             : 5-day simple moving average
      sma_20            : 20-day simple moving average
      ema_12            : 12-day exponential moving average
      ema_26            : 26-day exponential moving average
      rsi_14            : 14-day Relative Strength Index
      macd              : MACD line (EMA12 - EMA26)
      macd_signal       : 9-day EMA of MACD
      macd_histogram    : MACD - Signal
      bb_upper          : Bollinger Band upper (SMA20 + 2*std)
      bb_lower          : Bollinger Band lower (SMA20 - 2*std)
      bb_middle         : Bollinger Band middle (SMA20)
      volume_sma_20     : 20-day average volume
      volume_ratio      : today volume / 20-day avg volume
      is_bullish        : close > open
      trend             : UPTREND / DOWNTREND / SIDEWAYS
    """
    record_id:         str
    ticker:            str
    date:              date
    open:              float
    high:              float
    low:               float
    close:             float
    volume:            int

    # Returns and range
    daily_return_pct:  Optional[float]
    price_range:       Optional[float]
    price_range_pct:   Optional[float]
    vwap:              Optional[float]

    # Moving averages
    sma_5:             Optional[float]
    sma_20:            Optional[float]
    ema_12:            Optional[float]
    ema_26:            Optional[float]

    # Momentum
    rsi_14:            Optional[float]

    # MACD
    macd:              Optional[float]
    macd_signal:       Optional[float]
    macd_histogram:    Optional[float]

    # Bollinger Bands
    bb_upper:          Optional[float]
    bb_lower:          Optional[float]
    bb_middle:         Optional[float]

    # Volume analysis
    volume_sma_20:     Optional[float]
    volume_ratio:      Optional[float]

    # Derived
    is_bullish:        Optional[bool]
    trend:             Optional[str]

    enriched_at:       datetime
    source_record_id:  str


# ── GOLD ──────────────────────────────────────────────────────────────────────

class GoldSignal(BaseModel):
    """
    Gold layer — trading signal with momentum scoring.

    Signal generation logic:
      BUY  → RSI oversold + MACD bullish crossover + price above SMA20
      SELL → RSI overbought + MACD bearish crossover + price below SMA20
      HOLD → mixed or neutral signals

    Signal strength: 0 to 100 (based on how many indicators agree)
    """
    record_id:          str
    ticker:             str
    date:               date
    close:              float

    # Signal
    signal:             str            # BUY / SELL / HOLD
    signal_strength:    int            # 0-100
    signal_reasons:     str            # comma-separated reasons

    # Key indicator values at signal time
    rsi_14:             Optional[float]
    macd_histogram:     Optional[float]
    bb_position:        Optional[str]  # ABOVE_UPPER / BELOW_LOWER / INSIDE
    volume_signal:      Optional[str]  # HIGH_VOLUME / NORMAL / LOW_VOLUME
    trend:              Optional[str]

    # Risk metrics
    support_level:      Optional[float]   # recent low (potential support)
    resistance_level:   Optional[float]   # recent high (potential resistance)
    risk_reward_ratio:  Optional[float]

    generated_at:       datetime
    source_record_id:   str


# ── PIPELINE RESPONSE ─────────────────────────────────────────────────────────

class PipelineRunResult(BaseModel):
    stage:           str
    status:          str
    records_in:      int
    records_out:     int
    records_failed:  int
    duration_ms:     float
    dq_checks:       list
    run_at:          datetime
