"""
main.py
=======
Real-Time Stock Market Data Pipeline API

Architecture:
  WebSocket / REST (yfinance) → Ingestion
        ↓
  Bronze Layer  (raw tick/OHLCV data, validated)
        ↓
  Silver Layer  (OHLCV aggregation, technical indicators)
        ↓
  Gold Layer    (trading signals, momentum, backtesting)
        ↓
  FastAPI       (REST endpoints for all layers)
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.serving import (
    ingest, bronze, silver, gold, pipeline, health, backtest
)

app = FastAPI(
    title="Real-Time Stock Market Data Pipeline",
    description="""
## Real-Time Stock Market Data Pipeline API

A data-engineering oriented finance pipeline built on the Medallion Architecture.

### Pipeline Flow
```
Market Data (yfinance) → Bronze → Silver → Gold → Export
```

### Layers
- **Bronze**: Raw OHLCV data — validated, typed, schema-enforced
- **Silver**: Technical indicators — RSI, MACD, Bollinger Bands, Moving Averages
- **Gold**: Trading signals — BUY/SELL/HOLD with momentum scoring
- **Backtest**: Strategy backtesting — historical P&L simulation

### Data Engineering Concepts Demonstrated
- Medallion architecture (Bronze / Silver / Gold)
- ANSI-safe type casting and schema validation
- Incremental processing with watermark tracking
- Data quality checks per pipeline stage
- Technical indicator calculation pipeline
- Trading signal generation engine
- Historical backtesting framework
- Partitioned CSV export (Hive-style)
    """,
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(health.router,    prefix="/health",    tags=["Health"])
app.include_router(ingest.router,    prefix="/ingest",    tags=["Ingestion"])
app.include_router(pipeline.router,  prefix="/pipeline",  tags=["Pipeline"])
app.include_router(bronze.router,    prefix="/bronze",    tags=["Bronze Layer"])
app.include_router(silver.router,    prefix="/silver",    tags=["Silver Layer"])
app.include_router(gold.router,      prefix="/gold",      tags=["Gold Layer"])
app.include_router(backtest.router,  prefix="/backtest",  tags=["Backtesting"])


@app.get("/", tags=["Root"])
def root():
    return {
        "name":    "Real-Time Stock Market Data Pipeline",
        "version": "1.0.0",
        "docs":    "/docs",
        "pipeline": {
            "step_1_ingest":   "POST /ingest/fetch/{ticker}",
            "step_2_bronze":   "POST /pipeline/run/bronze",
            "step_3_silver":   "POST /pipeline/run/silver",
            "step_4_gold":     "POST /pipeline/run/gold",
            "step_5_backtest": "POST /backtest/run",
            "step_6_export":   "POST /pipeline/export",
            "full_pipeline":   "POST /pipeline/run/full/{ticker}",
        },
    }
