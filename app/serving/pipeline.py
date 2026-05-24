"""app/serving/pipeline.py"""
import time
from datetime import datetime
from fastapi import APIRouter, HTTPException
from app import store
from app.transformation.bronze_service import transform_raw_to_bronze, run_bronze_dq_checks
from app.transformation.silver_service import transform_bronze_to_silver, run_silver_dq_checks
from app.transformation.gold_service   import transform_silver_to_gold
from app.transformation.export_service import export_csv, export_json, list_output_files
from app.ingestion.fetcher             import fetch_ohlcv

router = APIRouter()


@router.post("/run/bronze")
def run_bronze():
    if not store.raw_records:
        raise HTTPException(400, "No raw records. Call POST /ingest/fetch/{ticker} first.")
    t = time.perf_counter()
    state = store.pipeline_state["raw_to_bronze"]
    state["status"] = "running"
    bronze_new = [transform_raw_to_bronze(r) for r in store.raw_records]
    store.bronze_records.extend(bronze_new)
    tickers = list(set(r.get("ticker") for r in bronze_new if r.get("ticker")))
    all_dq  = []
    for ticker in tickers:
        ticker_recs = [r for r in bronze_new if r.get("ticker") == ticker]
        dq = run_bronze_dq_checks(ticker_recs, ticker)
        store.dq_results.extend(dq)
        all_dq.extend(dq)
    valid   = sum(1 for r in bronze_new if r.get("is_valid"))
    invalid = len(bronze_new) - valid
    now     = datetime.utcnow()
    state.update({"last_processed_at": now.isoformat(), "records_processed": valid,
                  "records_failed": invalid, "watermark": now.isoformat(),
                  "status": "idle", "tickers_processed": tickers})
    return {
        "stage": "raw_to_bronze", "status": "success",
        "records_in": len(bronze_new), "records_valid": valid, "records_invalid": invalid,
        "tickers": tickers, "duration_ms": round((time.perf_counter()-t)*1000, 2),
        "dq_checks": all_dq, "next_step": "POST /pipeline/run/silver",
    }


@router.post("/run/silver")
def run_silver():
    valid_bronze = [r for r in store.bronze_records if r.get("is_valid")]
    if not valid_bronze:
        raise HTTPException(400, "No valid Bronze records. Run Bronze pipeline first.")
    t = time.perf_counter()
    state = store.pipeline_state["bronze_to_silver"]
    state["status"] = "running"
    tickers     = list(set(r.get("ticker") for r in valid_bronze if r.get("ticker")))
    all_silver  = []
    all_dq      = []
    for ticker in tickers:
        ticker_bronze = [r for r in valid_bronze if r.get("ticker") == ticker]
        silver_recs   = transform_bronze_to_silver(ticker_bronze)
        store.silver_records.extend(silver_recs)
        all_silver.extend(silver_recs)
        dq = run_silver_dq_checks(silver_recs, ticker)
        store.dq_results.extend(dq)
        all_dq.extend(dq)
    now = datetime.utcnow()
    state.update({"last_processed_at": now.isoformat(), "records_processed": len(all_silver),
                  "watermark": now.isoformat(), "status": "idle"})
    return {
        "stage": "bronze_to_silver", "status": "success",
        "records_in": len(valid_bronze), "records_out": len(all_silver),
        "tickers": tickers, "duration_ms": round((time.perf_counter()-t)*1000, 2),
        "dq_checks": all_dq, "next_step": "POST /pipeline/run/gold",
    }


@router.post("/run/gold")
def run_gold():
    if not store.silver_records:
        raise HTTPException(400, "No Silver records. Run Silver pipeline first.")
    t = time.perf_counter()
    state = store.pipeline_state["silver_to_gold"]
    state["status"] = "running"
    gold_recs = transform_silver_to_gold(store.silver_records)
    store.gold_records.extend(gold_recs)
    buy_count  = sum(1 for r in gold_recs if r.get("signal") == "BUY")
    sell_count = sum(1 for r in gold_recs if r.get("signal") == "SELL")
    hold_count = sum(1 for r in gold_recs if r.get("signal") == "HOLD")
    now = datetime.utcnow()
    state.update({"last_processed_at": now.isoformat(), "records_processed": len(gold_recs),
                  "watermark": now.isoformat(), "status": "idle"})
    # Latest signal per ticker
    latest = {}
    for r in sorted(gold_recs, key=lambda x: str(x.get("date",""))):
        latest[r["ticker"]] = {"signal": r["signal"], "strength": r["signal_strength"],
                               "date": str(r["date"]), "close": r["close"]}
    return {
        "stage": "silver_to_gold", "status": "success",
        "records_in": len(store.silver_records), "records_out": len(gold_recs),
        "signal_summary": {"BUY": buy_count, "SELL": sell_count, "HOLD": hold_count},
        "latest_signals": latest,
        "duration_ms": round((time.perf_counter()-t)*1000, 2),
        "next_step": "POST /backtest/run or POST /pipeline/export",
    }


@router.post("/run/full/{ticker}")
def run_full(ticker: str, period: str = "1y"):
    """Run complete pipeline for a single ticker end-to-end."""
    # Reset
    for lst in [store.raw_records, store.bronze_records,
                store.silver_records, store.gold_records]:
        lst.clear()
    # Fetch
    records = fetch_ohlcv(ticker.upper(), period=period)
    if not records:
        raise HTTPException(400, f"No data for {ticker}")
    store.raw_records.extend(records)
    # Run
    bronze = run_bronze()
    silver = run_silver()
    gold   = run_gold()
    return {
        "message": f"Full pipeline complete for {ticker.upper()}",
        "ticker":  ticker.upper(),
        "stages":  {"bronze": bronze, "silver": silver, "gold": gold},
    }


@router.post("/export")
def export_all(ticker: str = None):
    """Export all layers to output/ folder."""
    files = {}
    bronze_recs = store.bronze_records
    silver_recs = store.silver_records
    gold_recs   = store.gold_records
    if ticker:
        t = ticker.upper()
        bronze_recs = [r for r in bronze_recs if r.get("ticker") == t]
        silver_recs = [r for r in silver_recs if r.get("ticker") == t]
        gold_recs   = [r for r in gold_recs   if r.get("ticker") == t]
    if bronze_recs: files["bronze"] = export_csv(bronze_recs, "bronze", "ohlcv", ticker)
    if silver_recs: files["silver"] = export_csv(silver_recs, "silver", "indicators", ticker)
    if gold_recs:   files["gold"]   = export_csv(gold_recs,   "gold",   "signals", ticker)
    files["report"] = export_json({
        "pipeline_state": store.pipeline_state,
        "dq_summary": {"total": len(store.dq_results),
                       "passed": sum(1 for r in store.dq_results if r.get("passed"))},
        "record_counts": {"bronze": len(bronze_recs), "silver": len(silver_recs),
                          "gold": len(gold_recs)},
    }, "pipeline_report")
    return {"message": "Export complete", "files": files}


@router.get("/files")
def list_files():
    return {"output_files": list_output_files()}
