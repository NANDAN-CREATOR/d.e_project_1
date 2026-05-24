"""app/serving/health.py"""
from datetime import datetime
from fastapi import APIRouter
from app import store

router = APIRouter()

@router.get("/")
def health():
    tickers = list(set(r.get("ticker") for r in store.bronze_records if r.get("ticker")))
    return {
        "status": "healthy",
        "time":   datetime.utcnow().isoformat(),
        "pipeline": {
            "raw_records":    len(store.raw_records),
            "bronze_records": len(store.bronze_records),
            "silver_records": len(store.silver_records),
            "gold_records":   len(store.gold_records),
        },
        "tickers_loaded":  tickers,
        "pipeline_state":  store.pipeline_state,
        "dq_checks_run":   len(store.dq_results),
    }

@router.get("/dq")
def dq_results():
    total  = len(store.dq_results)
    passed = sum(1 for r in store.dq_results if r.get("passed"))
    return {
        "total": total, "passed": passed,
        "failed": total - passed,
        "pass_rate": round(passed / total, 4) if total else None,
        "results": store.dq_results[-50:],
    }

@router.delete("/reset")
def reset():
    for lst in [store.raw_records, store.bronze_records,
                store.silver_records, store.gold_records,
                store.dq_results, store.backtest_results]:
        lst.clear()
    for stage in store.pipeline_state:
        store.pipeline_state[stage].update({
            "last_processed_at": None, "records_processed": 0,
            "records_failed": 0, "watermark": "1900-01-01", "status": "idle",
        })
    return {"message": "Pipeline reset. All layers cleared."}
