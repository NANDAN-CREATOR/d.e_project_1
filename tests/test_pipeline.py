"""tests/test_pipeline.py — Full test suite for Stock Market Pipeline."""
import pytest
from fastapi.testclient import TestClient
from main import app
from app import store

client = TestClient(app)

@pytest.fixture(autouse=True)
def reset():
    client.delete("/health/reset")
    yield
    client.delete("/health/reset")

# ── Health ────────────────────────────────────────────────────────────────────
def test_health():
    r = client.get("/health/")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"

def test_root():
    r = client.get("/")
    assert r.status_code == 200
    assert "pipeline" in r.json()

# ── Ingestion ─────────────────────────────────────────────────────────────────
def test_fetch_ticker():
    r = client.post("/ingest/fetch/AAPL?period=1y")
    assert r.status_code == 200
    assert r.json()["records_added"] > 0
    assert r.json()["ticker"] == "AAPL"

def test_fetch_invalid_ticker_returns_sample():
    r = client.post("/ingest/fetch/INVALIDXYZ?period=1y")
    assert r.status_code == 200  # falls back to sample data

def test_list_raw():
    client.post("/ingest/fetch/AAPL?period=1y")
    r = client.get("/ingest/raw?ticker=AAPL")
    assert r.status_code == 200
    assert r.json()["total"] > 0

# ── Bronze ────────────────────────────────────────────────────────────────────
def test_bronze_no_data():
    r = client.post("/pipeline/run/bronze")
    assert r.status_code == 400

def test_bronze_success():
    client.post("/ingest/fetch/AAPL?period=1y")
    r = client.post("/pipeline/run/bronze")
    assert r.status_code == 200
    assert r.json()["records_valid"] > 0

def test_bronze_all_ohlcv_valid():
    client.post("/ingest/fetch/AAPL?period=1y")
    client.post("/pipeline/run/bronze")
    r = client.get("/bronze/ohlcv?ticker=AAPL&valid_only=true")
    recs = r.json()["records"]
    for rec in recs:
        assert rec["is_valid"] is True
        assert rec["high"] >= rec["low"]
        assert rec["close"] >= rec["low"]
        assert rec["close"] <= rec["high"]

def test_bronze_dq_checks_run():
    client.post("/ingest/fetch/AAPL?period=1y")
    client.post("/pipeline/run/bronze")
    r = client.get("/health/dq")
    assert r.json()["total"] > 0

# ── Silver ────────────────────────────────────────────────────────────────────
def test_silver_no_data():
    r = client.post("/pipeline/run/silver")
    assert r.status_code == 400

def test_silver_success():
    client.post("/ingest/fetch/AAPL?period=1y")
    client.post("/pipeline/run/bronze")
    r = client.post("/pipeline/run/silver")
    assert r.status_code == 200
    assert r.json()["records_out"] > 0

def test_silver_has_indicators():
    client.post("/ingest/fetch/AAPL?period=1y")
    client.post("/pipeline/run/bronze")
    client.post("/pipeline/run/silver")
    r = client.get("/silver/indicators?ticker=AAPL&limit=1")
    recs = r.json()["records"]
    assert len(recs) > 0
    rec = recs[0]
    assert "rsi_14"         in rec
    assert "macd"           in rec
    assert "macd_signal"    in rec
    assert "macd_histogram" in rec
    assert "bb_upper"       in rec
    assert "bb_lower"       in rec
    assert "sma_5"          in rec
    assert "sma_20"         in rec
    assert "vwap"           in rec
    assert "daily_return_pct" in rec

def test_silver_rsi_in_valid_range():
    client.post("/ingest/fetch/AAPL?period=1y")
    client.post("/pipeline/run/bronze")
    client.post("/pipeline/run/silver")
    r   = client.get("/silver/indicators?ticker=AAPL&limit=500")
    rsi = [rec["rsi_14"] for rec in r.json()["records"] if rec.get("rsi_14") is not None]
    for v in rsi:
        assert 0 <= v <= 100, f"RSI out of range: {v}"

def test_silver_bollinger_bands_valid():
    client.post("/ingest/fetch/AAPL?period=1y")
    client.post("/pipeline/run/bronze")
    client.post("/pipeline/run/silver")
    r = client.get("/silver/indicators?ticker=AAPL&limit=500")
    for rec in r.json()["records"]:
        if rec.get("bb_upper") and rec.get("bb_lower") and rec.get("bb_middle"):
            assert rec["bb_upper"] >= rec["bb_middle"] >= rec["bb_lower"]

def test_silver_performance_analytics():
    client.post("/ingest/fetch/AAPL?period=1y")
    client.post("/pipeline/run/bronze")
    client.post("/pipeline/run/silver")
    r = client.get("/silver/analytics/performance?ticker=AAPL")
    assert r.status_code == 200
    d = r.json()
    assert "avg_daily_return" in d
    assert "bullish_sessions" in d

# ── Gold ──────────────────────────────────────────────────────────────────────
def test_gold_no_data():
    r = client.post("/pipeline/run/gold")
    assert r.status_code == 400

def test_gold_success():
    client.post("/ingest/fetch/AAPL?period=1y")
    client.post("/pipeline/run/bronze")
    client.post("/pipeline/run/silver")
    r = client.post("/pipeline/run/gold")
    assert r.status_code == 200
    summary = r.json()["signal_summary"]
    assert "BUY" in summary
    assert "SELL" in summary
    assert "HOLD" in summary

def test_gold_signals_valid():
    client.post("/ingest/fetch/AAPL?period=1y")
    client.post("/pipeline/run/bronze")
    client.post("/pipeline/run/silver")
    client.post("/pipeline/run/gold")
    r = client.get("/gold/signals?ticker=AAPL&limit=500")
    for rec in r.json()["records"]:
        assert rec["signal"] in ("BUY", "SELL", "HOLD")
        assert 0 <= rec["signal_strength"] <= 100

def test_gold_latest_signals():
    client.post("/ingest/fetch/AAPL?period=1y")
    client.post("/pipeline/run/bronze")
    client.post("/pipeline/run/silver")
    client.post("/pipeline/run/gold")
    r = client.get("/gold/latest-signals")
    assert r.status_code == 200
    signals = r.json()["latest_signals"]
    assert len(signals) >= 1

# ── Full Pipeline ─────────────────────────────────────────────────────────────
def test_full_pipeline():
    r = client.post("/pipeline/run/full/AAPL?period=1y")
    assert r.status_code == 200
    stages = r.json()["stages"]
    assert stages["bronze"]["records_valid"] > 0
    assert stages["silver"]["records_out"] > 0
    assert stages["gold"]["signal_summary"]["BUY"] + \
           stages["gold"]["signal_summary"]["SELL"] + \
           stages["gold"]["signal_summary"]["HOLD"] > 0

# ── Backtesting ───────────────────────────────────────────────────────────────
def test_backtest_no_data():
    r = client.post("/backtest/run?ticker=AAPL")
    assert r.status_code == 400

def test_backtest_success():
    client.post("/pipeline/run/full/AAPL?period=2y")
    r = client.post("/backtest/run?ticker=AAPL&initial_cash=10000")
    assert r.status_code == 200
    d = r.json()
    assert "total_return_pct" in d
    assert "win_rate_pct"     in d
    assert "max_drawdown_pct" in d
    assert "sharpe_ratio"     in d
    assert d["initial_cash"]  == 10000.0

def test_backtest_trade_integrity():
    client.post("/pipeline/run/full/AAPL?period=2y")
    r = client.post("/backtest/run?ticker=AAPL")
    d = r.json()
    # Every BUY must be followed by SELL or no SELL (still holding)
    trades = d["trades"]
    actions = [t["action"] for t in trades]
    for i, action in enumerate(actions):
        if action == "SELL" and i > 0:
            assert actions[i-1] == "BUY", "SELL without preceding BUY"

# ── Export ────────────────────────────────────────────────────────────────────
def test_export(tmp_path, monkeypatch):
    import os
    monkeypatch.chdir(tmp_path)
    client.post("/pipeline/run/full/AAPL?period=1y")
    r = client.post("/pipeline/export?ticker=AAPL")
    assert r.status_code == 200
    assert "bronze" in r.json()["files"]
    assert "silver" in r.json()["files"]
    assert "gold"   in r.json()["files"]
