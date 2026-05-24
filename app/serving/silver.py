"""app/serving/silver.py"""
from fastapi import APIRouter
from app import store
router = APIRouter()

@router.get("/indicators")
def get_silver(ticker: str = None, limit: int = 20, offset: int = 0):
    recs = store.silver_records
    if ticker: recs = [r for r in recs if r.get("ticker","").upper() == ticker.upper()]
    return {"total": len(recs), "records": recs[offset:offset+limit]}

@router.get("/analytics/rsi-extremes")
def rsi_extremes(ticker: str = None):
    recs = [r for r in store.silver_records if r.get("rsi_14") is not None]
    if ticker: recs = [r for r in recs if r.get("ticker","").upper() == ticker.upper()]
    oversold   = [r for r in recs if r["rsi_14"] < 30]
    overbought = [r for r in recs if r["rsi_14"] > 70]
    return {"oversold_count": len(oversold), "overbought_count": len(overbought),
            "oversold": oversold[-5:], "overbought": overbought[-5:]}

@router.get("/analytics/performance")
def performance_summary(ticker: str = None):
    recs = [r for r in store.silver_records if r.get("daily_return_pct") is not None]
    if ticker: recs = [r for r in recs if r.get("ticker","").upper() == ticker.upper()]
    if not recs: return {"message": "No data"}
    returns = [r["daily_return_pct"] for r in recs]
    return {
        "ticker":          ticker,
        "total_sessions":  len(recs),
        "bullish_sessions": sum(1 for r in recs if r.get("is_bullish")),
        "bearish_sessions": sum(1 for r in recs if not r.get("is_bullish")),
        "avg_daily_return": round(sum(returns)/len(returns), 4),
        "max_gain":        round(max(returns), 4),
        "max_loss":        round(min(returns), 4),
        "positive_days":   sum(1 for r in returns if r > 0),
        "negative_days":   sum(1 for r in returns if r < 0),
    }
