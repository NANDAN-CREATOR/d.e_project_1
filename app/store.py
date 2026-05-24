"""
app/store.py
============
In-memory data store — simulates the medallion pipeline layers.

In production this would be:
  raw_records     → Landing zone (S3 / ADLS raw prefix)
  bronze_records  → Delta Lake Bronze table
  silver_records  → Delta Lake Silver table (with indicators)
  gold_records    → Delta Lake Gold table (with signals)

Pipeline state tracks watermarks — same concept as
Delta Lake streaming checkpoints.
"""

from datetime import datetime
from typing import Any, Dict, List

# ── Layer stores ──────────────────────────────────────────────────────────────
raw_records:    List[Dict[str, Any]] = []  # raw market data as fetched
bronze_records: List[Dict[str, Any]] = []  # validated OHLCV
silver_records: List[Dict[str, Any]] = []  # with technical indicators
gold_records:   List[Dict[str, Any]] = []  # with trading signals

# ── Pipeline state — watermarks per stage ─────────────────────────────────────
pipeline_state: Dict[str, Any] = {
    "raw_to_bronze": {
        "last_processed_at": None,
        "records_processed": 0,
        "records_failed":    0,
        "watermark":         "1900-01-01",
        "status":            "idle",
        "tickers_processed": [],
    },
    "bronze_to_silver": {
        "last_processed_at": None,
        "records_processed": 0,
        "records_failed":    0,
        "watermark":         "1900-01-01",
        "status":            "idle",
    },
    "silver_to_gold": {
        "last_processed_at": None,
        "records_processed": 0,
        "records_failed":    0,
        "watermark":         "1900-01-01",
        "status":            "idle",
    },
}

# ── Data quality log ──────────────────────────────────────────────────────────
dq_results: List[Dict[str, Any]] = []

# ── Backtest results ──────────────────────────────────────────────────────────
backtest_results: List[Dict[str, Any]] = []
