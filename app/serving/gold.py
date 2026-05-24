"""app/serving/gold.py"""
from fastapi import APIRouter
from app import store
router = APIRouter()

@router.get("/signals")
def get_signals(ticker: str = None, signal: str = None, limit: int = 20, offset: int = 0):
    recs = store.gold_records
    if ticker: recs = [r for r in recs if r.get("ticker","").upper() == ticker.upper()]
    if signal: recs = [r for r in recs if r.get("signal","").upper() == signal.upper()]
    return {"total": len(recs), "records": recs[offset:offset+limit]}

@router.get("/latest-signals")
def latest_signals():
    latest = {}
    for r in sorted(store.gold_records, key=lambda x: str(x.get("date",""))):
        latest[r["ticker"]] = r
    return {"latest_signals": list(latest.values())}

@router.get("/analytics/buy-opportunities")
def buy_opportunities(min_strength: int = 60):
    recs = [r for r in store.gold_records
            if r.get("signal") == "BUY" and r.get("signal_strength", 0) >= min_strength]
    recs = sorted(recs, key=lambda x: str(x.get("date","")), reverse=True)
    return {"total": len(recs), "min_strength": min_strength, "opportunities": recs[:20]}

@router.get("/analytics/signal-distribution")
def signal_distribution(ticker: str = None):
    recs = store.gold_records
    if ticker: recs = [r for r in recs if r.get("ticker","").upper() == ticker.upper()]
    if not recs: return {"message": "No data"}
    total = len(recs)
    buy   = sum(1 for r in recs if r.get("signal") == "BUY")
    sell  = sum(1 for r in recs if r.get("signal") == "SELL")
    hold  = sum(1 for r in recs if r.get("signal") == "HOLD")
    return {
        "total": total,
        "BUY":  {"count": buy,  "pct": round(buy/total*100,1)},
        "SELL": {"count": sell, "pct": round(sell/total*100,1)},
        "HOLD": {"count": hold, "pct": round(hold/total*100,1)},
        "avg_signal_strength": round(sum(r.get("signal_strength",0) for r in recs)/total, 1),
    }
