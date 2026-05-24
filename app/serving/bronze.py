"""app/serving/bronze.py"""
from fastapi import APIRouter
from app import store
router = APIRouter()

@router.get("/ohlcv")
def get_bronze(ticker: str = None, valid_only: bool = False, limit: int = 20, offset: int = 0):
    recs = store.bronze_records
    if ticker: recs = [r for r in recs if r.get("ticker","").upper() == ticker.upper()]
    if valid_only: recs = [r for r in recs if r.get("is_valid")]
    return {"total": len(recs), "valid": sum(1 for r in recs if r.get("is_valid")),
            "invalid": sum(1 for r in recs if not r.get("is_valid")),
            "records": recs[offset:offset+limit]}

@router.get("/quarantine")
def quarantine():
    bad = [r for r in store.bronze_records if not r.get("is_valid")]
    return {"total": len(bad), "records": bad}
