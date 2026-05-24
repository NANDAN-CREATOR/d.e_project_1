"""app/serving/backtest.py"""
from fastapi import APIRouter, HTTPException
from app import store
from app.transformation.gold_service import run_backtest
from app.transformation.export_service import export_json

router = APIRouter()

@router.post("/run")
def run_bt(ticker: str, initial_cash: float = 10000.0,
           position_size: float = 0.95, min_strength: int = 60):
    """
    Run a backtest for a ticker using the BUY/SELL signals in the Gold layer.
    Returns full P&L analysis, win rate, max drawdown, and Sharpe ratio.
    """
    if not store.gold_records:
        raise HTTPException(400, "No Gold records. Run the full pipeline first.")
    result = run_backtest(store.gold_records, ticker.upper(),
                          initial_cash, position_size, min_strength)
    if "error" in result:
        raise HTTPException(404, result["error"])
    store.backtest_results.append(result)
    return result

@router.post("/export/{ticker}")
def export_backtest(ticker: str):
    results = [r for r in store.backtest_results if r.get("ticker") == ticker.upper()]
    if not results:
        raise HTTPException(404, f"No backtest results for {ticker}")
    path = export_json(results[-1], f"backtest_{ticker.upper()}")
    return {"message": "Backtest exported", "file": path}

@router.get("/results")
def get_results(ticker: str = None):
    results = store.backtest_results
    if ticker: results = [r for r in results if r.get("ticker") == ticker.upper()]
    return {"total": len(results), "results": [
        {k: v for k, v in r.items() if k != "trades"} for r in results
    ]}
