"""
app/transformation/bronze_service.py
======================================
Bronze Layer — validates and types raw market data.

Mirrors a Databricks Bronze notebook:
  - ANSI-safe type casting (None on failure, not exception)
  - Schema enforcement
  - Invalid record quarantine
  - Data quality checks
"""

import uuid
from datetime import datetime, date
from typing import Any, Dict, List, Optional, Tuple

from app.utils.logger import get_logger

logger = get_logger(__name__)

_NULL_SENTINELS = {"none", "null", "n/a", "na", "nan", "", "-", "0.0"}


# ── Safe cast helpers ─────────────────────────────────────────────────────────

def _safe_float(value: Any) -> Tuple[Optional[float], Optional[str]]:
    if value is None:
        return None, None
    if str(value).strip().lower() in _NULL_SENTINELS:
        return None, None
    try:
        f = float(str(value).strip().replace(",", ""))
        if f <= 0:
            return None, f"Non-positive price value: {value}"
        return round(f, 6), None
    except (ValueError, TypeError):
        return None, f"Cannot cast '{value}' to float"


def _safe_int(value: Any) -> Tuple[Optional[int], Optional[str]]:
    f, err = _safe_float(value)
    if err or f is None:
        return None, err
    return int(f), None


def _safe_date(value: Any) -> Tuple[Optional[date], Optional[str]]:
    if value is None or str(value).strip().lower() in _NULL_SENTINELS:
        return None, None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%m/%d/%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(str(value).strip()[:10], fmt[:8]).date(), None
        except ValueError:
            continue
    return None, f"Cannot parse date '{value}'"


# ── Bronze transformation ─────────────────────────────────────────────────────

def transform_raw_to_bronze(raw: Dict[str, Any]) -> Dict[str, Any]:
    """
    Apply Bronze transformation to a raw OHLCV record.

    Validates:
      - All price fields are positive floats
      - Volume is a positive integer
      - Date is parseable
      - High >= Low (basic OHLC sanity check)
      - Close is within High-Low range
    """
    errors = []
    now    = datetime.utcnow()

    open_p,    e = _safe_float(raw.get("open"));      e and errors.append(e)
    high_p,    e = _safe_float(raw.get("high"));      e and errors.append(e)
    low_p,     e = _safe_float(raw.get("low"));       e and errors.append(e)
    close_p,   e = _safe_float(raw.get("close"));     e and errors.append(e)
    volume,    e = _safe_int(raw.get("volume"));       e and errors.append(e)
    adj_close, e = _safe_float(raw.get("adj_close")); # optional, no error
    tdate,     e = _safe_date(raw.get("date"));       e and errors.append(e)

    # OHLC sanity checks
    if all(v is not None for v in [high_p, low_p, open_p, close_p]):
        if high_p < low_p:
            errors.append(f"High ({high_p}) < Low ({low_p}) — invalid OHLC")
        if close_p > high_p:
            errors.append(f"Close ({close_p}) > High ({high_p}) — invalid OHLC")
        if close_p < low_p:
            errors.append(f"Close ({close_p}) < Low ({low_p}) — invalid OHLC")

    ticker = str(raw.get("ticker", "")).strip().upper()
    if not ticker:
        errors.append("Empty ticker symbol")

    return {
        "record_id":   str(uuid.uuid4()),
        "ticker":      ticker or None,
        "date":        tdate,
        "open":        open_p,
        "high":        high_p,
        "low":         low_p,
        "close":       close_p,
        "volume":      volume,
        "adj_close":   adj_close,
        "source":      raw.get("source"),
        "ingested_at": now,
        "is_valid":    len(errors) == 0 and bool(ticker),
        "error_reason": "; ".join(errors) if errors else None,
        "_raw_ref":    raw.get("_raw_id"),
    }


# ── DQ checks ─────────────────────────────────────────────────────────────────

def run_bronze_dq_checks(records: List[Dict[str, Any]], ticker: str) -> List[Dict[str, Any]]:
    if not records:
        return []

    total        = len(records)
    valid_count  = sum(1 for r in records if r.get("is_valid"))
    null_close   = sum(1 for r in records if r.get("close") is None)
    null_volume  = sum(1 for r in records if r.get("volume") is None)
    null_date    = sum(1 for r in records if r.get("date")  is None)
    now          = datetime.utcnow()

    return [
        {
            "check_name":   "validity_rate",
            "ticker":       ticker,
            "layer":        "bronze",
            "passed":       valid_count / total >= 0.95,
            "actual_value": round(valid_count / total, 4),
            "threshold":    0.95,
            "description":  "At least 95% of records must pass OHLC validation",
            "checked_at":   now,
        },
        {
            "check_name":   "close_completeness",
            "ticker":       ticker,
            "layer":        "bronze",
            "passed":       null_close / total <= 0.02,
            "actual_value": round(null_close / total, 4),
            "threshold":    0.02,
            "description":  "Close price null rate must be < 2%",
            "checked_at":   now,
        },
        {
            "check_name":   "volume_completeness",
            "ticker":       ticker,
            "layer":        "bronze",
            "passed":       null_volume / total <= 0.02,
            "actual_value": round(null_volume / total, 4),
            "threshold":    0.02,
            "description":  "Volume null rate must be < 2%",
            "checked_at":   now,
        },
        {
            "check_name":   "minimum_record_count",
            "ticker":       ticker,
            "layer":        "bronze",
            "passed":       total >= 20,
            "actual_value": float(total),
            "threshold":    20.0,
            "description":  "Minimum 20 records required for indicator calculation",
            "checked_at":   now,
        },
    ]
