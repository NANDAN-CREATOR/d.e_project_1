"""app/serving/ingest.py"""
from fastapi import APIRouter, HTTPException
from app import store
from app.ingestion.fetcher import fetch_ohlcv

router = APIRouter()

@router.post("/fetch/{ticker}")
def fetch_ticker(ticker: str, period: str = "1y", interval: str = "1d"):
    """Fetch OHLCV data for a ticker. Falls back to synthetic data if real data unavailable."""
    records = fetch_ohlcv(ticker.upper(), period=period, interval=interval)
    if not records:
        raise HTTPException(400, f"Could not generate data for {ticker}.")
    store.raw_records.extend(records)
    source = records[0].get("source", "unknown")
    return {
        "message":       f"Loaded {len(records)} records for {ticker.upper()}",
        "ticker":        ticker.upper(),
        "records_added": len(records),
        "source":        source,
        "total_raw":     len(store.raw_records),
        "date_range":    {"from": records[0].get("date"), "to": records[-1].get("date")},
        "next_step":     "POST /pipeline/run/bronze",
    }

@router.post("/fetch/multiple")
def fetch_multiple(tickers: list[str], period: str = "1y"):
    results = {}
    for ticker in tickers:
        records = fetch_ohlcv(ticker.upper(), period=period)
        store.raw_records.extend(records)
        results[ticker.upper()] = len(records)
    return {"fetched": results, "total_raw": len(store.raw_records)}

@router.get("/raw")
def list_raw(ticker: str = None, limit: int = 20, offset: int = 0):
    recs = store.raw_records
    if ticker:
        recs = [r for r in recs if r.get("ticker","").upper() == ticker.upper()]
    return {"total": len(recs), "records": recs[offset:offset+limit]}