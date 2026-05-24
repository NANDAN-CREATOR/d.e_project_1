"""
app/transformation/gold_service.py
=====================================
Gold Layer — trading signal generation engine.

Signal Logic:
  BUY  signals: RSI oversold + MACD crossover + price above SMA20 + high volume
  SELL signals: RSI overbought + MACD crossover + price below SMA20 + high volume
  HOLD signals: mixed or neutral indicators

Signal Strength (0-100): based on how many indicators agree
Each confirming indicator adds to the strength score.

Backtesting:
  Given a strategy, simulate historical trades
  Calculate P&L, win rate, max drawdown, Sharpe ratio
"""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.utils.logger import get_logger

logger = get_logger(__name__)


# ── Signal generation ─────────────────────────────────────────────────────────

def _bb_position(close: float, bb_upper: Optional[float], bb_lower: Optional[float]) -> Optional[str]:
    if bb_upper is None or bb_lower is None:
        return None
    if close >= bb_upper:
        return "ABOVE_UPPER"
    elif close <= bb_lower:
        return "BELOW_LOWER"
    return "INSIDE"


def _volume_signal(volume_ratio: Optional[float]) -> Optional[str]:
    if volume_ratio is None:
        return None
    if volume_ratio >= 1.5:
        return "HIGH_VOLUME"
    elif volume_ratio <= 0.5:
        return "LOW_VOLUME"
    return "NORMAL"


def generate_signal(rec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Generate BUY / SELL / HOLD signal for a single Silver record.

    Scoring system:
      BUY  indicators each add +20 to strength score:
        1. RSI < 30 (oversold)
        2. MACD histogram > 0 and rising (bullish momentum)
        3. Close > SMA20 (above trend)
        4. Close > SMA5 (short-term bullish)
        5. Volume ratio > 1.5 (confirmed by volume)

      SELL indicators each add +20 to strength score:
        1. RSI > 70 (overbought)
        2. MACD histogram < 0 and falling (bearish momentum)
        3. Close < SMA20 (below trend)
        4. Close < SMA5 (short-term bearish)
        5. Volume ratio > 1.5 (confirmed by volume)
    """
    close        = rec.get("close")
    rsi          = rec.get("rsi_14")
    macd_hist    = rec.get("macd_histogram")
    sma_20       = rec.get("sma_20")
    sma_5        = rec.get("sma_5")
    bb_upper     = rec.get("bb_upper")
    bb_lower     = rec.get("bb_lower")
    vol_ratio    = rec.get("volume_ratio")
    trend        = rec.get("trend")
    now          = datetime.utcnow()

    buy_score    = 0
    sell_score   = 0
    buy_reasons  = []
    sell_reasons = []

    # ── RSI signals ──────────────────────────────────────────────────────────
    if rsi is not None:
        if rsi < 30:
            buy_score += 25
            buy_reasons.append(f"RSI_OVERSOLD({rsi:.1f})")
        elif rsi > 70:
            sell_score += 25
            sell_reasons.append(f"RSI_OVERBOUGHT({rsi:.1f})")
        elif rsi < 45:
            buy_score += 10
            buy_reasons.append(f"RSI_LOW({rsi:.1f})")
        elif rsi > 55:
            sell_score += 10
            sell_reasons.append(f"RSI_HIGH({rsi:.1f})")

    # ── MACD signals ─────────────────────────────────────────────────────────
    if macd_hist is not None:
        if macd_hist > 0:
            buy_score += 20
            buy_reasons.append(f"MACD_BULLISH({macd_hist:.3f})")
        else:
            sell_score += 20
            sell_reasons.append(f"MACD_BEARISH({macd_hist:.3f})")

    # ── Moving average signals ────────────────────────────────────────────────
    if close and sma_20:
        if close > sma_20:
            buy_score += 20
            buy_reasons.append("ABOVE_SMA20")
        else:
            sell_score += 20
            sell_reasons.append("BELOW_SMA20")

    if close and sma_5:
        if close > sma_5:
            buy_score += 15
            buy_reasons.append("ABOVE_SMA5")
        else:
            sell_score += 15
            sell_reasons.append("BELOW_SMA5")

    # ── Bollinger Band signals ────────────────────────────────────────────────
    bb_pos = _bb_position(close, bb_upper, bb_lower)
    if bb_pos == "BELOW_LOWER":
        buy_score += 20
        buy_reasons.append("BB_OVERSOLD")
    elif bb_pos == "ABOVE_UPPER":
        sell_score += 20
        sell_reasons.append("BB_OVERBOUGHT")

    # ── Volume confirmation ───────────────────────────────────────────────────
    vol_sig = _volume_signal(vol_ratio)
    if vol_sig == "HIGH_VOLUME":
        # Volume confirms the dominant signal
        if buy_score > sell_score:
            buy_score += 15
            buy_reasons.append("HIGH_VOLUME_CONFIRM")
        elif sell_score > buy_score:
            sell_score += 15
            sell_reasons.append("HIGH_VOLUME_CONFIRM")

    # ── Determine final signal ────────────────────────────────────────────────
    if buy_score >= 60 and buy_score > sell_score:
        signal  = "BUY"
        strength = min(buy_score, 100)
        reasons  = buy_reasons
    elif sell_score >= 60 and sell_score > buy_score:
        signal  = "SELL"
        strength = min(sell_score, 100)
        reasons  = sell_reasons
    else:
        signal  = "HOLD"
        strength = max(buy_score, sell_score)
        reasons  = buy_reasons + sell_reasons

    # ── Support and resistance (recent high/low) ──────────────────────────────
    support    = rec.get("low")
    resistance = rec.get("high")
    rr_ratio   = None
    if signal == "BUY" and close and support and resistance:
        risk   = close - support
        reward = resistance - close
        if risk > 0:
            rr_ratio = round(reward / risk, 2)

    return {
        "record_id":         str(uuid.uuid4()),
        "ticker":            rec["ticker"],
        "date":              rec["date"],
        "close":             close,
        "signal":            signal,
        "signal_strength":   strength,
        "signal_reasons":    ", ".join(reasons),
        "rsi_14":            rsi,
        "macd_histogram":    macd_hist,
        "bb_position":       bb_pos,
        "volume_signal":     vol_sig,
        "trend":             trend,
        "support_level":     support,
        "resistance_level":  resistance,
        "risk_reward_ratio": rr_ratio,
        "generated_at":      now,
        "source_record_id":  rec["record_id"],
    }


def transform_silver_to_gold(silver_records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Apply signal generation to all Silver records."""
    results = []
    for rec in silver_records:
        if rec.get("rsi_14") is not None:  # need at least RSI to generate a signal
            results.append(generate_signal(rec))
    return results


# ── Backtesting engine ────────────────────────────────────────────────────────

def run_backtest(
    gold_records:  List[Dict[str, Any]],
    ticker:        str,
    initial_cash:  float = 10000.0,
    position_size: float = 0.95,
    min_strength:  int   = 60,
) -> Dict[str, Any]:
    """
    Simulate historical trading based on BUY/SELL signals.

    Strategy:
      - Start with initial_cash
      - BUY when signal=BUY and strength >= min_strength
        Use position_size * available_cash to buy shares
      - SELL when signal=SELL and we hold shares
        Sell all shares
      - Track every trade, P&L, and portfolio value

    Returns a summary of backtest performance including:
      - Total return %
      - Win rate
      - Max drawdown
      - Sharpe ratio (annualised)
      - All trade details
    """
    records = sorted(
        [r for r in gold_records if r.get("ticker") == ticker],
        key=lambda x: str(x.get("date", ""))
    )

    if not records:
        return {"error": f"No Gold records found for {ticker}"}

    cash       = initial_cash
    shares     = 0.0
    buy_price  = 0.0
    trades     = []
    portfolio_values = []
    peak_value = initial_cash

    for rec in records:
        close    = rec.get("close")
        signal   = rec.get("signal")
        strength = rec.get("signal_strength", 0)
        date_str = str(rec.get("date"))

        if close is None:
            continue

        portfolio_value = cash + shares * close
        portfolio_values.append(portfolio_value)
        peak_value = max(peak_value, portfolio_value)

        # BUY logic
        if signal == "BUY" and strength >= min_strength and shares == 0 and cash > 0:
            invest     = cash * position_size
            shares     = invest / close
            buy_price  = close
            cash      -= invest
            trades.append({
                "date":      date_str,
                "action":    "BUY",
                "price":     close,
                "shares":    round(shares, 4),
                "value":     round(invest, 2),
                "strength":  strength,
            })

        # SELL logic
        elif signal == "SELL" and strength >= min_strength and shares > 0:
            proceeds   = shares * close
            pnl        = proceeds - (shares * buy_price)
            pnl_pct    = round((close - buy_price) / buy_price * 100, 2)
            cash      += proceeds
            trades.append({
                "date":      date_str,
                "action":    "SELL",
                "price":     close,
                "shares":    round(shares, 4),
                "value":     round(proceeds, 2),
                "pnl":       round(pnl, 2),
                "pnl_pct":   pnl_pct,
                "strength":  strength,
            })
            shares     = 0.0
            buy_price  = 0.0

    # Final portfolio value
    final_value = cash + shares * records[-1]["close"] if records else cash
    total_return_pct = round((final_value - initial_cash) / initial_cash * 100, 2)

    # Win rate
    sell_trades = [t for t in trades if t["action"] == "SELL"]
    winning     = [t for t in sell_trades if t.get("pnl", 0) > 0]
    win_rate    = round(len(winning) / len(sell_trades) * 100, 1) if sell_trades else 0.0

    # Max drawdown
    max_drawdown = 0.0
    peak = portfolio_values[0] if portfolio_values else initial_cash
    for val in portfolio_values:
        peak         = max(peak, val)
        drawdown     = (peak - val) / peak * 100
        max_drawdown = max(max_drawdown, drawdown)

    # Sharpe ratio (annualised, assuming 252 trading days)
    if len(portfolio_values) > 1:
        daily_returns = [
            (portfolio_values[i] - portfolio_values[i-1]) / portfolio_values[i-1]
            for i in range(1, len(portfolio_values))
        ]
        avg_return = sum(daily_returns) / len(daily_returns)
        variance   = sum((r - avg_return)**2 for r in daily_returns) / len(daily_returns)
        std_dev    = variance ** 0.5
        risk_free  = 0.05 / 252  # 5% annual risk-free rate
        sharpe     = round(((avg_return - risk_free) / std_dev) * (252 ** 0.5), 2) if std_dev > 0 else 0.0
    else:
        sharpe = 0.0

    return {
        "ticker":            ticker,
        "strategy":          f"Signal-based (min_strength={min_strength})",
        "period_start":      str(records[0]["date"]) if records else None,
        "period_end":        str(records[-1]["date"]) if records else None,
        "initial_cash":      initial_cash,
        "final_value":       round(final_value, 2),
        "total_return_pct":  total_return_pct,
        "total_trades":      len(trades),
        "buy_signals":       len([t for t in trades if t["action"] == "BUY"]),
        "sell_signals":      len([t for t in trades if t["action"] == "SELL"]),
        "win_rate_pct":      win_rate,
        "max_drawdown_pct":  round(max_drawdown, 2),
        "sharpe_ratio":      sharpe,
        "final_cash":        round(cash, 2),
        "final_shares":      round(shares, 4),
        "trades":            trades,
        "run_at":            datetime.utcnow().isoformat(),
    }
