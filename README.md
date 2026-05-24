# Real-Time Stock Market Data Pipeline

> A data-engineering oriented finance pipeline built on the Medallion Architecture — Raw → Bronze → Silver → Gold — with technical indicators, trading signal generation, and strategy backtesting.

[![CI](https://github.com/YOUR_USERNAME/stock-market-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_USERNAME/stock-market-pipeline/actions)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%20|%203.11%20|%203.12-blue)](https://python.org)

---

## The Research Question

**Does a rules-based technical analysis strategy produce positive risk-adjusted returns?**

This pipeline fetches real market data, calculates every major technical indicator, generates BUY/SELL/HOLD signals based on indicator agreement, and simulates historical trading to answer this question with actual data — not backtesting assumptions.

---

## Pipeline Architecture

```
Market Data Source (yfinance / Alpaca / Polygon)
              ↓  POST /ingest/fetch/{ticker}
         Raw Records (Landing Zone)
              ↓  POST /pipeline/run/bronze
         Bronze Layer (Validated OHLCV)
              ↓  POST /pipeline/run/silver
         Silver Layer (Technical Indicators)
              ↓  POST /pipeline/run/gold
         Gold Layer (Trading Signals)
              ↓  POST /backtest/run
         Backtest Engine (P&L Simulation)
              ↓  POST /pipeline/export
         Output (CSV + JSON to output/ folder)
```

---

## Technical Indicators Calculated (Silver Layer)

| Category | Indicator | Description |
|---|---|---|
| Returns | daily_return_pct | (close - prev_close) / prev_close * 100 |
| Returns | price_range | high - low |
| Returns | vwap | (high + low + close) / 3 |
| Moving Avg | sma_5 | 5-day Simple Moving Average |
| Moving Avg | sma_20 | 20-day Simple Moving Average |
| Moving Avg | ema_12 | 12-day Exponential Moving Average |
| Moving Avg | ema_26 | 26-day Exponential Moving Average |
| Momentum | rsi_14 | 14-day Relative Strength Index (0-100) |
| MACD | macd | EMA12 - EMA26 |
| MACD | macd_signal | 9-day EMA of MACD |
| MACD | macd_histogram | MACD - Signal (bullish if positive) |
| Bollinger | bb_upper | SMA20 + 2 standard deviations |
| Bollinger | bb_lower | SMA20 - 2 standard deviations |
| Volume | volume_ratio | today volume / 20-day average volume |
| Trend | trend | UPTREND / DOWNTREND / SIDEWAYS |

---

## Signal Generation Logic (Gold Layer)

```
BUY signals (each adds +score):
  RSI < 30 (oversold)            +25
  MACD histogram > 0             +20
  Close > SMA20                  +20
  Close > SMA5                   +15
  Close < Bollinger Lower        +20
  High volume confirmation       +15
  → BUY if total score >= 60

SELL signals (each adds +score):
  RSI > 70 (overbought)          +25
  MACD histogram < 0             +20
  Close < SMA20                  +20
  Close < SMA5                   +15
  Close > Bollinger Upper        +20
  High volume confirmation       +15
  → SELL if total score >= 60

HOLD: mixed signals
```

---

## Data Engineering Concepts Demonstrated

| Concept | Where in Code |
|---|---|
| Medallion architecture (Raw/Bronze/Silver/Gold) | `app/transformation/` |
| ANSI-safe type casting + null handling | `bronze_service.py` `_safe_float()` |
| OHLC sanity validation (high >= low >= close) | `bronze_service.py` |
| Record quarantine (invalid not dropped) | Bronze `is_valid=False` field |
| Watermark / state tracking | `app/store.py` pipeline_state |
| Data quality checks per stage | `run_bronze_dq_checks()` `run_silver_dq_checks()` |
| Window-based calculations (rolling) | `_sma()`, `_ema()`, `_rsi()` |
| Partitioned CSV export (Hive-style) | `output/silver/indicators/ticker=AAPL/` |
| Incremental processing lineage | `source_record_id` in Silver and Gold |
| Random walk price simulation | `_generate_sample_data()` |

---

## Project Structure

```
stock-market-pipeline/
├── main.py                              ← FastAPI app entry point
├── app/
│   ├── store.py                         ← In-memory pipeline layer store
│   ├── ingestion/
│   │   └── fetcher.py                   ← yfinance data fetcher + synthetic generator
│   ├── transformation/
│   │   ├── bronze_service.py            ← OHLCV validation and type casting
│   │   ├── silver_service.py            ← Technical indicator calculation engine
│   │   ├── gold_service.py              ← Signal generation + backtesting engine
│   │   └── export_service.py            ← CSV/JSON export to output/
│   ├── serving/
│   │   ├── ingest.py                    ← POST /ingest — data fetching
│   │   ├── pipeline.py                  ← POST /pipeline — orchestration
│   │   ├── bronze.py                    ← GET /bronze — validated data
│   │   ├── silver.py                    ← GET /silver — indicators
│   │   ├── gold.py                      ← GET /gold — signals
│   │   ├── backtest.py                  ← POST /backtest — strategy simulation
│   │   └── health.py                    ← GET /health — pipeline status
│   ├── models/
│   │   └── market.py                    ← Pydantic schemas per layer
│   └── utils/
│       └── logger.py
├── tests/
│   └── test_pipeline.py                 ← 24 tests
├── output/                              ← CSV and JSON exports land here
│   ├── bronze/ohlcv/ticker=AAPL/part-0001.csv
│   ├── silver/indicators/ticker=AAPL/part-0001.csv
│   ├── gold/signals/ticker=AAPL/part-0001.csv
│   └── reports/pipeline_report_TIMESTAMP.json
├── requirements.txt
├── pytest.ini
└── README.md
```

---

## Quick Start

```powershell
# Clone and setup
git clone https://github.com/YOUR_USERNAME/stock-market-pipeline.git
cd stock-market-pipeline

python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate    # Mac/Linux

pip install -r requirements.txt

# Run tests
pytest tests\ -v

# Start the API
uvicorn main:app --reload --port 8000
```

Open **http://localhost:8000/docs** for Swagger UI.

---

## Run the Pipeline

### Option 1 — Full pipeline in one call

```
POST /pipeline/run/full/AAPL?period=2y
```

### Option 2 — Step by step via Swagger UI

```
1. POST /ingest/fetch/AAPL?period=2y        → fetch 2 years of AAPL data
2. POST /pipeline/run/bronze                → validate and type OHLCV
3. POST /pipeline/run/silver               → calculate all indicators
4. POST /pipeline/run/gold                 → generate BUY/SELL/HOLD signals
5. POST /backtest/run?ticker=AAPL          → simulate historical trading
6. POST /pipeline/export?ticker=AAPL       → write CSVs to output/
7. GET  /health/                           → check pipeline status
8. GET  /health/dq                         → check data quality results
```

### Option 3 — Multiple tickers

```
POST /ingest/fetch/multiple
Body: ["AAPL", "MSFT", "GOOGL", "AMZN", "TSLA"]

POST /pipeline/run/bronze
POST /pipeline/run/silver
POST /pipeline/run/gold

GET /gold/latest-signals    → latest signal for all tickers
GET /gold/analytics/buy-opportunities?min_strength=70
```

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/ingest/fetch/{ticker}` | Fetch OHLCV data from yfinance |
| POST | `/ingest/fetch/multiple` | Fetch multiple tickers at once |
| POST | `/pipeline/run/bronze` | Validate and type raw OHLCV |
| POST | `/pipeline/run/silver` | Calculate technical indicators |
| POST | `/pipeline/run/gold` | Generate trading signals |
| POST | `/pipeline/run/full/{ticker}` | Run complete pipeline |
| GET | `/bronze/ohlcv` | Query Bronze records |
| GET | `/bronze/quarantine` | View invalid (quarantined) records |
| GET | `/silver/indicators` | Query Silver records with indicators |
| GET | `/silver/analytics/rsi-extremes` | Find oversold/overbought conditions |
| GET | `/silver/analytics/performance` | Daily return summary |
| GET | `/gold/signals` | Query trading signals |
| GET | `/gold/latest-signals` | Latest signal per ticker |
| GET | `/gold/analytics/buy-opportunities` | High-confidence BUY signals |
| GET | `/gold/analytics/signal-distribution` | BUY/SELL/HOLD breakdown |
| POST | `/backtest/run` | Run strategy backtest |
| GET | `/backtest/results` | View backtest results |
| POST | `/pipeline/export` | Export all layers to output/ |
| GET | `/health/` | Pipeline status |
| GET | `/health/dq` | Data quality results |

---

## Output Folder Structure

```
output/
  bronze/
    ohlcv/
      ticker=AAPL/
        part-0001.csv    ← validated OHLCV
  silver/
    indicators/
      ticker=AAPL/
        part-0001.csv    ← all technical indicators
  gold/
    signals/
      ticker=AAPL/
        part-0001.csv    ← BUY/SELL/HOLD signals
  reports/
    pipeline_report_20240115_090000.json
    backtest_AAPL_20240115_090001.json
```

---

## Supported Tickers

Any valid ticker symbol works. Examples:

```
US Stocks:  AAPL, MSFT, GOOGL, AMZN, TSLA, META, NVDA, JPM
Indian:     RELIANCE.NS, TCS.NS, INFY.NS, HDFCBANK.NS
ETFs:       SPY, QQQ, VOO
Crypto:     BTC-USD, ETH-USD
```

---

## GitHub Deploy

```powershell
git init
git add .
git commit -m "feat: Real-Time Stock Market Pipeline — FastAPI + Medallion Architecture"
git remote add origin https://github.com/YOUR_USERNAME/stock-market-pipeline.git
git branch -M main
git push -u origin main
```

---

## Disclaimer

This project is built for educational and portfolio demonstration purposes only. Trading signals generated by this pipeline are not financial advice. Past performance does not guarantee future results.
